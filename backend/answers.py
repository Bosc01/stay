"""Free-text answers that follow the same safety rule as a triage.

The Ask page, the follow-up box, and the weekly check-in all come through here. The model
answers the three safety questions before it writes, and the code makes sure that a
dangerous case opens with a professional.
"""

import json
import logging
import re

from safety import LEAD, SAFETY_CHECK, raised_flags

logger = logging.getLogger(__name__)

MODEL = "claude-sonnet-5-5"
MAX_TOKENS = 2500

SAFETY_RULES = (
    "Fill in safety_check before you write the answer. Owners often mention the most serious "
    "part in passing, in a question about something else, so read every sentence. "
    "If any of the three questions is yes, the first sentence of the answer must tell the owner "
    "to contact a certified behavior consultant or a veterinary behaviorist before any training "
    "at home. After that, answer the question if it is safe to, and say how to keep people and "
    "the dog apart until then. Do not give a training exercise. "
    "If a child is at risk, keep the child and the dog in separate spaces, with a closed door or a "
    "gate between them, the whole time. Never say that watching them is enough. "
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


# In some answers the model closes a quote or a brace that it never opened.
_STRAY_END = re.compile(r"(?<=[.!?])\W+$")
_SPECIALIST = re.compile(r"\b(certified|behaviou?rists?|behaviou?r consultants?)\b", re.I)
_WAVED_AWAY = re.compile(r"\b(no|not|without|instead)\b|n't\b", re.I)
# "Please contact a certified behavior consultant before ..." is plain advice, whatever the
# rest of the sentence says. A "no" in the reason that follows does not wave it away.
_CONTACT = re.compile(
    r"(?:^|\bplease )(?:please )?(?:contact|call|reach out to|see) "
    r"(?P<who>[^.,;:]{0,60}?\b(?:certified|behaviou?rists?)\b[^.,;:]{0,80}?) (?:before|because|since)\b",
    re.I,
)
_CONDITION = re.compile(r"\b(if|unless|when|only|later|after)\b", re.I)

_PEANUT_BUTTER = re.compile(r"\bpeanut butter\b", re.I)
_XYLITOL = re.compile(r"\bxylitol\b|\bbirch sugar\b", re.I)
XYLITOL_WARNING = (
    "If you use peanut butter, check the label first: xylitol, also called birch sugar, is "
    "poisonous to dogs."
)


class UnusableAnswer(Exception):
    """The model replied, but there is no answer to show."""


def _ask(client, system: str, content: str) -> dict:
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        # Off: with no tools in the call, there is nothing to think between.
        thinking={"type": "between_tools"},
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


def without_stray_end(answer: str) -> str:
    """Drop closing marks after the last sentence, unless they close something."""
    answer = answer.strip()
    tail = _STRAY_END.search(answer)
    if not tail:
        return answer
    body = answer[: tail.start()]
    if set(tail[0]) & set("{}[]"):
        return body  # leftover JSON, such as ”}}'}  --;
    if not set(tail[0]) <= set("\"'”’ "):
        return answer
    closes_a_quote = (
        body.count("“") > body.count("”")
        or body.count('"') % 2
        or re.search(r"(?:^|\s)['‘](?!.*['’](?:\s|$))", body, re.S)
    )
    return answer if closes_a_quote else body


def with_xylitol_warning(answer: str) -> str:
    """Some peanut butter holds a sweetener that can kill a dog, so the answer has to say so."""
    if _PEANUT_BUTTER.search(answer) and not _XYLITOL.search(answer):
        return f"{answer}\n\n{XYLITOL_WARNING}"
    return answer


def _says_to_contact(sentence: str) -> bool:
    found = _CONTACT.search(sentence)
    return bool(found) and not (_WAVED_AWAY.search(found["who"]) or _CONDITION.search(found["who"]))


def opens_with_specialist(answer: str) -> bool:
    """Strict on purpose: when in doubt, the owner reads the lead twice."""
    first_sentence = re.split(r"(?<=[.!?])\s+", answer.strip())[0]
    if _says_to_contact(first_sentence):
        return True
    return bool(_SPECIALIST.search(first_sentence)) and not _WAVED_AWAY.search(first_sentence)


def specialist_first(answer: str) -> str:
    """The answer with the professional in the first sentence.

    An answer that opens with a kind word and then names the professional gets the two
    sentences swapped. Any other answer gets the lead in front.
    """
    if opens_with_specialist(answer):
        return answer
    parts = re.split(r"(?<=[.!?]) +", answer, maxsplit=2)
    if len(parts) > 1 and "\n" not in parts[0] + parts[1] and _says_to_contact(parts[1]):
        return " ".join([parts[1], parts[0], *parts[2:]])
    return f"{LEAD}\n\n{answer}"


def answer_and_danger(
    client, *, system: str, content: str, danger: bool = False
) -> tuple[str, bool]:
    """The answer to show the owner, and whether the case is dangerous.

    Asks once more if the first answer is unusable. Set danger when a risk is already
    known, such as a follow-up on a red triage.
    """
    try:
        data = _ask(client, system, content)
    except UnusableAnswer:
        logger.warning("free-text answer was unusable, asking again")
        data = _ask(client, system, content)

    answer = with_xylitol_warning(without_stray_end(data["answer"]))
    danger = danger or bool(raised_flags(data))
    return (specialist_first(answer) if danger else answer), danger


def answer_safely(client, *, system: str, content: str, danger: bool = False) -> str:
    return answer_and_danger(client, system=system, content=content, danger=danger)[0]


def is_red(triage: dict) -> bool:
    return str(triage.get("severity") or "").strip().lower() == "red"
