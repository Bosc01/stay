"""Free-text answers that follow the same safety rule as a triage.

The Ask page and the follow-up box both call answer_safely. The model answers the three
safety questions before it writes, and the code makes sure that a dangerous case opens
with a professional.
"""

import json
import logging
import re

from safety import LEAD, SAFETY_CHECK, raised_flags

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-5"
MAX_TOKENS = 1000

SAFETY_RULES = (
    "Fill in safety_check before you write the answer. Owners often mention the most serious "
    "part in passing, in a question about something else, so read every sentence. "
    "If any of the three questions is yes, the first sentence of the answer must tell the owner "
    "to contact a certified behavior consultant or a veterinary behaviorist before any training "
    "at home. After that, answer the question if it is safe to, and say how to keep people and "
    "the dog apart until then. Do not give a training exercise. "
    "If all three are no, just answer the question."
)

SCHEMA = {
    "type": "object",
    # The model writes the properties in this order, so safety_check has to be first.
    "properties": {
        "safety_check": {
            **SAFETY_CHECK,
            "description": "Answer this first, from everything the owner wrote.",
        },
        "answer": {"type": "string", "description": "What the owner reads."},
    },
    "required": ["safety_check", "answer"],
    "additionalProperties": False,
}


_SPECIALIST = re.compile(r"\b(certified|behaviou?rists?|behaviou?r consultants?)\b", re.I)
_WAVED_AWAY = re.compile(r"\b(no|not|without|instead)\b|n't\b", re.I)


class UnusableAnswer(Exception):
    """The model replied, but there is no answer to show."""


def _ask(client, system: str, content: str) -> dict:
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        thinking={"type": "disabled"},
        system=f"{system}\n\n{SAFETY_RULES}",
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
    )
    text = next((b.text for b in response.content if getattr(b, "type", None) == "text"), "")
    try:
        data = json.loads(text)
        if data["answer"].strip():
            return data
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    raise UnusableAnswer("the model returned no usable answer")


def opens_with_specialist(answer: str) -> bool:
    """Strict on purpose: when in doubt, the owner reads the lead twice."""
    first_sentence = re.split(r"(?<=[.!?])\s+", answer.strip())[0]
    return bool(_SPECIALIST.search(first_sentence)) and not _WAVED_AWAY.search(first_sentence)


def answer_safely(client, *, system: str, content: str, danger: bool = False) -> str:
    """The answer to show the owner, asked for once more if the first one is unusable.

    Set danger when a risk is already known, such as a follow-up on a red triage.
    """
    try:
        data = _ask(client, system, content)
    except UnusableAnswer:
        logger.warning("free-text answer was unusable, asking again")
        data = _ask(client, system, content)

    answer = data["answer"].strip()
    if (danger or raised_flags(data)) and not opens_with_specialist(answer):
        return f"{LEAD}\n\n{answer}"
    return answer
