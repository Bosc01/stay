import logging

import anthropic
from fastapi import APIRouter, HTTPException

from answers import answer_safely
from models import AskRequest
from ratelimit import limited

logger = logging.getLogger(__name__)

router = APIRouter()
client = anthropic.Anthropic()

SYSTEM_PROMPT = (
    "You are a knowledgeable dog behavior assistant. The owner has come "
    "directly with a question about their dog's behavior. Answer warmly "
    "and specifically. Give a direct answer first, then explain the "
    "reasoning. Keep it under 200 words. No em dashes. No bullet points "
    "unless essential."
)


@router.post("/ask", dependencies=[limited("ask")])
def ask(req: AskRequest):
    try:
        answer_text = answer_safely(client, system=SYSTEM_PROMPT, content=req.question)
    except Exception as e:
        logger.error("ask failed: %s", e)
        raise HTTPException(status_code=502, detail="Could not get an answer right now.")

    return {"answer": answer_text}
