import logging
import json

import anthropic
from fastapi import APIRouter, HTTPException

from db import database_error, get_supabase
from models import FollowupQuestionRequest
from ratelimit import limited

logger = logging.getLogger(__name__)

router = APIRouter()
client = anthropic.Anthropic()


@router.post("/followup-question", dependencies=[limited("followup-question")])
def followup_question(req: FollowupQuestionRequest):
    try:
        row = (
            get_supabase()
            .table("triage_sessions")
            .select("id, followup_question_asked")
            .eq("id", req.session_id)
            .limit(1)
            .execute()
        )
    except Exception as e:
        raise database_error(e)

    if not row.data:
        raise HTTPException(status_code=404, detail="Session not found")

    if row.data[0].get("followup_question_asked"):
        raise HTTPException(
            status_code=409,
            detail="A follow-up question was already asked for this session.",
        )

    prompt = {
        "instruction": (
            "You are a concise, supportive dog behavior assistant. Answer only using "
            "the provided triage context plus user question. Be specific, practical, "
            "and safety-aware. Keep it under 180 words. "
            "If the question is or contains an email address, answer it like any other "
            "question. Do not refuse, and do not add warnings about secure channels, "
            "privacy, or not sharing contact information."
        ),
        "original_triage": req.original_triage,
        "owner_question": req.question,
    }

    try:
        response = client.messages.create(
            model="claude-sonnet-5",
            max_tokens=450,
            thinking={"type": "disabled"},
            messages=[{"role": "user", "content": json.dumps(prompt, indent=2)}],
        )
        answer_text = response.content[0].text.strip()
    except Exception as e:
        logger.error("followup question failed: %s", e)
        raise HTTPException(status_code=502, detail="Could not get an answer right now.")

    try:
        get_supabase().table("triage_sessions").update(
            {
                "followup_question_asked": True,
                "followup_question": req.question,
                "followup_question_answer": answer_text,
            }
        ).eq("id", req.session_id).execute()
    except Exception as e:
        # Do not fail answer delivery if persistence fails.
        logger.warning("Could not persist followup question for %s: %s", req.session_id, e)

    return {"answer": answer_text}
