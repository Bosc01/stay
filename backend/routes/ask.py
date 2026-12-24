import logging

from fastapi import APIRouter, HTTPException

from llm import MODEL, client
from models import AskRequest
from ratelimit import limited

logger = logging.getLogger(__name__)

router = APIRouter()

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
        response = client.messages.create(
            model=MODEL,
            max_tokens=500,
            thinking={"type": "disabled"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": req.question}],
        )
        answer_text = response.content[0].text.strip()
    except Exception as e:
        logger.error("ask failed: %s", e)
        raise HTTPException(status_code=502, detail="Could not get an answer right now.")

    return {"answer": answer_text}
