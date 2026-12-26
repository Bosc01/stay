import json
import logging
import uuid

import anthropic
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import ValidationError

from db import get_supabase
from models import Source, TriageIntake, TriageResult
from routes.events import log_event
from prompts.system import (
    OWNER_CONTEXT,
    REFERENCE_MATERIAL_INSTRUCTIONS,
    SUDDEN_ONSET_PRIORITY,
    SYSTEM_PROMPT,
)
from ratelimit import allow_request, client_ip
from retrieval import format_reference_block, select_sources
from safety import TRIAGE_SCHEMA, apply_safety_rules, contradicts_itself, raised_flags

logger = logging.getLogger(__name__)

router = APIRouter()
client = anthropic.Anthropic()

MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 3000
# Adaptive thinking spends tokens on reasoning before the JSON, so the ceiling
# has to leave room for both.
MAX_TOKENS_THINKING = 6000


class BrokenAnswer(HTTPException):
    """The model answered, but the answer cannot be used. Worth asking again."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=detail)


def needs_deeper_reasoning(intake: TriageIntake) -> bool:
    """True for the cases where a wrong answer does real harm.

    Everything else stays on the cheaper no-thinking path. Kept separate from
    run_triage so the split can be tested without calling the API.
    """
    return bool(
        intake.sudden_onset
        or intake.behavior_intensity == 3
        or "aggress" in (intake.behavior_type or "").lower()
    )


def build_system_blocks(intake: TriageIntake, docs: list) -> list[dict]:
    """The system prompt as content blocks.

    SYSTEM_PROMPT is identical on every request, so it is sent as its own
    cached block. Everything that varies per owner goes in later blocks, after
    the cache breakpoint, otherwise the prefix changes and nothing ever hits.
    """
    blocks: list[dict] = [
        {
            "type": "text",
            "text": SYSTEM_PROMPT,
            "cache_control": {"type": "ephemeral"},
        },
        {
            "type": "text",
            "text": OWNER_CONTEXT.replace(
                "{owner_experience}", intake.owner_experience or "Not specified"
            ).replace("{prior_training}", intake.prior_training or "Not specified"),
        },
    ]
    if intake.sudden_onset:
        blocks.append({"type": "text", "text": SUDDEN_ONSET_PRIORITY.strip()})
    if docs:
        blocks.append(
            {
                "type": "text",
                "text": f"{REFERENCE_MATERIAL_INSTRUCTIONS.strip()}\n\n{format_reference_block(docs)}",
            }
        )
    return blocks


def ask_model(intake: TriageIntake, docs: list, deeper: bool) -> str:
    """One model call. Returns the text of the answer."""
    # The model thinks unless told not to. With no tools in the call,
    # between_tools means off. Each path keeps one fixed setting: a thinking change
    # between requests invalidates the cache, so mixing them per request would
    # cost the cached prefix every time.
    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS_THINKING if deeper else MAX_TOKENS,
            thinking={"type": "adaptive"} if deeper else {"type": "between_tools"},
            system=build_system_blocks(intake, docs),
            messages=[{"role": "user", "content": json.dumps(intake.model_dump(), indent=2)}],
            output_config={
                "effort": "high",
                "format": {"type": "json_schema", "schema": TRIAGE_SCHEMA},
            },
        )
    except anthropic.APIError as e:
        logger.error("triage call failed: %s", e)
        raise HTTPException(status_code=502, detail="Triage is not available right now. Please try again.")

    # Cache reads cost about a tenth of base input price. If read stays 0 across
    # requests, the cached prefix is being invalidated or is under the model's
    # minimum cacheable size, and the breakpoint above is doing nothing.
    usage = getattr(response, "usage", None)
    logger.info(
        "triage path=%s sources=%s cache read=%s write=%s uncached=%s",
        "thinking" if deeper else "standard",
        [d.slug for d in docs],
        getattr(usage, "cache_read_input_tokens", 0),
        getattr(usage, "cache_creation_input_tokens", 0),
        getattr(usage, "input_tokens", 0),
    )

    # On the thinking path content[0] is a thinking block, so find the text one.
    raw_text = next(
        (b.text for b in response.content if getattr(b, "type", None) == "text"),
        None,
    )
    if raw_text is None:
        raise BrokenAnswer("Claude response contained no text block.")
    return raw_text


def parse_answer(raw_text: str) -> dict:
    """The answer as a dict that is known to fit TriageResult."""
    raw_text = raw_text.replace("—", "-").replace("–", "-")

    try:
        raw_text = raw_text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(raw_text)
    except json.JSONDecodeError as e:
        # Logged here rather than on every request: this is the one moment the
        # raw text is worth the space it takes in the log.
        logger.error("Claude returned unparseable JSON: %s\n%s", e, raw_text)
        raise BrokenAnswer(
            "Claude did not return valid JSON. "
            f"{e.msg} (line {e.lineno}, column {e.colno}). "
            "The full raw response was written to the server log."
        )

    try:
        TriageResult.model_validate(data)
    except ValidationError as e:
        logger.error("Claude JSON failed TriageResult validation: %s", e)
        raise BrokenAnswer(f"Claude JSON could not be validated as TriageResult: {e}")
    return data


def get_answer(intake: TriageIntake, docs: list) -> dict:
    """The model's answer, asking once more if the first one is broken or unsafe.

    The second try always uses the thinking path. If that fails, a first answer
    that could be read is still used, and apply_safety_rules corrects it.
    """
    first = None
    try:
        first = parse_answer(ask_model(intake, docs, needs_deeper_reasoning(intake)))
        if not contradicts_itself(first):
            return first
        logger.warning("triage saw a safety risk but did not rate it red, asking again")
    except BrokenAnswer:
        logger.warning("triage answer was unusable, asking again")

    try:
        second = parse_answer(ask_model(intake, docs, deeper=True))
    except HTTPException:
        if first is None:
            raise
        return first

    # A danger that the first answer saw still counts if the second one leaves it out.
    seen = dict.fromkeys(raised_flags(first or {}), True)
    return {**second, "safety_check": {**(second.get("safety_check") or {}), **seen}}


def run_triage(
    intake: TriageIntake, dry_run: bool = False, session_id: str | None = None
) -> tuple[TriageResult, str | None]:
    """Get a triage from the model, enforce the safety rules, and store the session.

    dry_run skips the Supabase insert entirely and returns session_id None,
    so evals and local runs never touch production data. session_id, when
    given, is the id the session is stored under; otherwise one is minted.
    Raises HTTPException on an upstream or parse failure.
    """
    docs = select_sources(intake)
    result = TriageResult(**apply_safety_rules(get_answer(intake, docs)))

    # Sources come from retrieval, not from the model, so the link is always real.
    result.sources = [Source(name=d.name, org=d.org, url=d.url) for d in docs]

    if dry_run:
        return result, None

    session_id = session_id or str(uuid.uuid4())

    try:
        supabase = get_supabase()

        intake_data = json.loads(json.dumps(intake.model_dump(), default=str))
        result_data = json.loads(json.dumps(result.model_dump(), default=str))

        # Intake text and the dog's name are the owner's, so they are not
        # logged. Severity and behavior type are enough to spot a bad pattern.
        logger.debug(
            "storing session behavior_type=%s severity=%s",
            intake.behavior_type,
            result.severity,
        )

        supabase.table("triage_sessions").insert(
            {
                "id": session_id,
                "intake": intake_data,
                "result": result_data,
                "email": None,
                "referral_source": intake.referral_source,
                "dog_name": intake.dog_name,
            }
        ).execute()

        logger.info("stored triage session %s", session_id)

    except Exception:
        # The owner still gets their triage; only the session record is lost.
        logger.exception("Supabase insert failed for session %s", session_id)
        session_id = None

    return result, session_id


def _funnel_session_id(raw: str | None) -> str:
    """The browser's id when it is a real UUID, so the funnel can follow it."""
    try:
        return str(uuid.UUID(raw))
    except (TypeError, ValueError):
        return str(uuid.uuid4())


# Plain def, not async: the Claude and Supabase clients block, so FastAPI must
# run this in its threadpool or one slow triage stalls every other request.
@router.post("/triage")
def triage(intake: TriageIntake, request: Request, background_tasks: BackgroundTasks):
    if not allow_request(client_ip(request)):
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
        )

    funnel_id = _funnel_session_id(intake.session_id)
    result, session_id = run_triage(intake, session_id=funnel_id)
    # Only a stored session counts: when the insert fails the browser swaps in
    # its own id, so later steps would land under a different one.
    if session_id:
        background_tasks.add_task(log_event, session_id, "triage_completed")
    return {**result.model_dump(), "session_id": session_id}
