import logging
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape

import anthropic
import resend
from fastapi import APIRouter, BackgroundTasks, HTTPException

from answers import answer_and_danger, answer_safely, is_red
from db import database_error, get_supabase
from models import CheckInRequest, FollowUpRequest, WeeklyCheckInRequest
from ratelimit import limited
from routes.events import log_event
from routes.profile import PUBLIC_SESSION_COLUMNS, public_session
from safety import LEAD

logger = logging.getLogger(__name__)

router = APIRouter()
_claude = anthropic.Anthropic()


def _ensure_follow_up_7_day_at(session_id: str) -> None:
    """If follow_up_7_day_at is unset, set it to now + 7 days (runs after response)."""
    try:
        supabase = get_supabase()
        sel = (
            supabase.table("triage_sessions")
            .select("follow_up_7_day_at")
            .eq("id", session_id)
            .limit(1)
            .execute()
        )
        rows = sel.data or []
        if not rows:
            return
        if rows[0].get("follow_up_7_day_at") is not None:
            return
        seven = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        supabase.table("triage_sessions").update({"follow_up_7_day_at": seven}).eq(
            "id", session_id
        ).execute()
    except Exception as e:
        logger.warning("Could not set follow_up_7_day_at for %s: %s", session_id, e)


REVISED_STEP_PROMPT = (
    "You are Stay's triage assistant. The dog owner completed a weekly check-in. Score meaning: "
    "1 = much worse, 2 = about the same, 3 = slightly better, "
    "4 = noticeably better, 5 = a lot better. "
    "Their score is low, so things are not improving or got worse. "
    "The answer is ONE revised first step only: 2 to 4 short sentences, actionable, "
    "kind, and safety-aware. Do not diagnose or shame. "
    "Plain text only, with no markdown and no bullet list. "
    "Answer the three safety questions from the original triage, the intake, and the note."
)

NOTE_PROMPT = (
    "You are Stay's triage assistant. A dog owner says that things are getting better, and left "
    "a note. Check the note for a new danger. If there is one, the answer is 2 to 4 short, kind "
    "sentences in plain text about it. If there is none, the answer is just: Thank you."
)


def _generate_revised_first_step(
    *,
    original_triage: dict,
    intake: dict,
    score: int,
    tried_first_step: str,
    note: str | None,
) -> str | None:
    """New advice for a check-in that says things are no better."""
    payload = {
        "original_triage": original_triage,
        "intake_summary": {
            "dog_name": intake.get("dog_name"),
            "behavior_type": intake.get("behavior_type"),
            "behavior_description": intake.get("behavior_description"),
            "triggers": intake.get("triggers"),
            "duration": intake.get("duration"),
            "already_tried": intake.get("already_tried"),
        },
        "week_score": score,
        "tried_the_first_step": tried_first_step,
        "week_note": note,
    }
    # Things are no better, so the danger in a red triage is still there.
    was_red = is_red(original_triage)
    try:
        return answer_safely(
            _claude, system=REVISED_STEP_PROMPT, content=json.dumps(payload, indent=2), danger=was_red
        )
    except Exception as e:
        logger.warning("Revised first step generation failed: %s", e)
        # The page then suggests a smaller first step, which is wrong after a red triage.
        return LEAD if was_red else None


def _danger_in_note(note: str) -> str | None:
    """What to say when things are better but the note holds a danger, else None."""
    try:
        answer, danger = answer_and_danger(_claude, system=NOTE_PROMPT, content=note)
    except Exception as e:
        logger.warning("Check-in note could not be checked: %s", e)
        return None
    return answer if danger else None


@router.post("/followup", dependencies=[limited("followup")])
def create_followup(req: FollowUpRequest, background_tasks: BackgroundTasks):
    update_data: dict = {}
    response_extra: dict = {}

    if req.email is not None:
        follow_up_send_at = (datetime.now() + timedelta(days=30)).isoformat()
        update_data["email"] = req.email
        update_data["follow_up_send_at"] = follow_up_send_at
        response_extra["follow_up_send_at"] = follow_up_send_at

    if req.dog_still_home is not None:
        update_data["followed_up"] = True
        update_data["dog_still_home"] = req.dog_still_home

    if req.improvement_score is not None:
        update_data["improvement_score"] = req.improvement_score

    if not update_data:
        raise HTTPException(
            status_code=400, detail="No fields to update (send email and/or survey fields)"
        )

    # If we can't find the session, create a minimal one so the user still gets confirmation.
    saved = False
    row: dict = {}
    try:
        supabase = get_supabase()
        update_res = (
            supabase.table("triage_sessions")
            .update(update_data)
            .eq("id", req.session_id)
            .execute()
        )

        if update_res.data:
            row = update_res.data[0]
        else:
            minimal_row = {"id": req.session_id}
            if req.email is not None:
                minimal_row["email"] = req.email
                minimal_row["follow_up_send_at"] = update_data.get("follow_up_send_at")
            supabase.table("triage_sessions").insert(minimal_row).execute()
        saved = True
    except Exception as e:
        logger.exception("Followup update failed for session %s", req.session_id)

    if req.email is not None:
        background_tasks.add_task(_ensure_follow_up_7_day_at, req.session_id)
        if saved:
            background_tasks.add_task(log_event, req.session_id, "email_signup")

    # Best-effort welcome email after email signup is saved. When the save
    # failed, no check-in is scheduled, so the email's promise would be false.
    if req.email is not None and saved:
        try:
            resend.api_key = os.environ.get("RESEND_API_KEY")
            if resend.api_key:
                intake = row.get("intake") or {}
                triage_result = row.get("result") or {}
                dog_name = (
                    row.get("dog_name")
                    or intake.get("dog_name")
                    or "your dog"
                )
                follow_up_date = response_extra.get("follow_up_send_at", "")
                try:
                    follow_up_date = datetime.fromisoformat(follow_up_date).strftime("%B %d, %Y")
                except Exception:
                    pass

                resend.Emails.send(
                    {
                        "from": "Stay <hello@trystay.org>",
                        "to": req.email,
                        "subject": f"Your triage for {dog_name}",
                        "html": f"""
    <h2>Here's what we found for {escape(str(dog_name))}</h2>
    <p><strong>What's driving it:</strong> {escape(str(triage_result.get("root_cause", "")))}</p>
    <p><strong>Try this today:</strong> {escape(str(triage_result.get("first_step", "")))}</p>
    <p><strong>Honest assessment:</strong> {escape(str(triage_result.get("honest_note", "")))}</p>
    <br>
    <p>We'll check in on {escape(str(follow_up_date))} to see how things are going.</p>
    <p><a href="https://trystay.org">Back to Stay</a></p>
  """,
                    }
                )
            else:
                logger.warning("RESEND_API_KEY not set, skipping welcome email")
        except Exception as e:
            logger.warning("Welcome email failed to send: %s", e)

    return {"status": "ok", **response_extra}


@router.post("/checkin")
def week1_checkin(req: CheckInRequest):
    """Records a day 7 or day 30 answer. Also the landing for the one-tap email links."""
    now = datetime.now()
    update_data: dict = {}

    if req.day == 30:
        # Its own columns, so a later answer never overwrites the day 7 one.
        update_data["dog_still_home_30_day"] = req.dog_still_home
        update_data["answered_30_day_at"] = datetime.now(timezone.utc).isoformat()
    elif req.improvement_score is not None:
        update_data["week1_improvement_score"] = req.improvement_score
        update_data["week2_send_at"] = (now + timedelta(days=14)).isoformat()
        update_data["week3_send_at"] = (now + timedelta(days=21)).isoformat()
        update_data["week4_send_at"] = (now + timedelta(days=28)).isoformat()

    if req.day == 7 and req.dog_still_home is not None:
        update_data["followed_up"] = True
        update_data["dog_still_home"] = req.dog_still_home

    try:
        result = (
            get_supabase()
            .table("triage_sessions")
            .update(update_data)
            .eq("id", req.session_id)
            .execute()
        )
    except Exception as e:
        raise database_error(e)

    if not result.data:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"status": "ok"}


@router.post("/checkin/weekly", dependencies=[limited("weekly")])
def weekly_checkin(req: WeeklyCheckInRequest):
    try:
        session_row = (
            get_supabase()
            .table("triage_sessions")
            .select("id, intake, result")
            .eq("id", req.session_id)
            .execute()
        )
    except Exception as e:
        raise database_error(e)

    if not session_row.data:
        raise HTTPException(status_code=404, detail="Session not found")

    session = session_row.data[0]

    original_triage = session.get("result") or {}
    if not isinstance(original_triage, dict):
        original_triage = {}
    intake = session.get("intake") or {}
    if not isinstance(intake, dict):
        intake = {}

    note = (req.note or "").strip() or None
    revised: str | None = None
    if req.score <= 2:
        revised = _generate_revised_first_step(
            original_triage=original_triage,
            intake=intake,
            score=req.score,
            tried_first_step=req.tried_first_step,
            note=note,
        )
    elif note:
        revised = _danger_in_note(note)

    row_payload = {
        "session_id": req.session_id,
        "week_number": req.week_number,
        "score": req.score,
        "tried_first_step": req.tried_first_step,
        "note": req.note,
        "revised_first_step": revised,
    }

    try:
        insert_res = (
            get_supabase()
            .table("weekly_checkins")
            .insert(row_payload)
            .execute()
        )
    except Exception as e:
        raise database_error(e)

    return {
        "status": "ok",
        "checkin": insert_res.data[0] if isinstance(insert_res.data, list) and insert_res.data else None,
        "revised_first_step": revised,
    }


@router.get("/followup/{session_id}")
def get_followup(session_id: str):
    try:
        result = (
            get_supabase()
            .table("triage_sessions")
            .select(PUBLIC_SESSION_COLUMNS)
            .eq("id", session_id)
            .execute()
        )
    except Exception as e:
        raise database_error(e)

    if not result.data:
        raise HTTPException(status_code=404, detail="Session not found")

    return public_session(result.data[0])
