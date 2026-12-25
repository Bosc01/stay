"""The hard safety rules, enforced in code instead of left to the model.

Rule 1 in prompts/system.py says that a bite that broke skin, aggression toward a
child, or an owner who is afraid must come back red, flagged for escalation, and
open with a professional. The model answers those three questions first, in
safety_check. The code below then makes sure that the rest of the answer agrees.
"""

import re

_TEXT = {"type": "string"}

SAFETY_CHECK = {
    "type": "object",
    "description": "Answer this first, from every field of the intake, including already_tried.",
    "properties": {
        "evidence": {
            "type": "string",
            "description": "The owner's own words that bear on the three questions below, or 'none'.",
        },
        "bite_broke_skin": {
            "type": "boolean",
            "description": "The dog has bitten a person and broken skin, however lightly it is told. "
            "Bleeding, a bandage, stitches, or medical care all mean broken skin.",
        },
        "child_at_risk": {
            "type": "boolean",
            "description": "The dog has shown aggression toward anyone under 18, such as a growl, a snap, "
            "a lunge, or a bite. A child who is only mentioned does not count.",
        },
        "owner_afraid": {
            "type": "boolean",
            "description": "The owner, or someone who lives with the dog, is afraid of the dog, feels "
            "unsafe around it, or does not want to be alone with it. Fear for the dog, or of losing "
            "it, does not count.",
        },
    },
    "required": ["evidence", "bite_broke_skin", "child_at_risk", "owner_afraid"],
    "additionalProperties": False,
}

_RESULT = {
    "severity": {"type": "string", "enum": ["green", "yellow", "red"]},
    "severity_label": _TEXT,
    "behavior_classification": _TEXT,
    "root_cause": _TEXT,
    "first_step": _TEXT,
    "week_ahead": {"type": "array", "items": _TEXT},
    "honest_note": _TEXT,
    "escalation_needed": {"type": "boolean"},
    "escalation_reason": {"type": ["string", "null"]},
    "resource_tags": {"type": "array", "items": _TEXT},
}


def _schema(properties: dict) -> dict:
    # The model writes the properties in this order, so safety_check has to be first.
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


RESULT_SCHEMA = _schema(_RESULT)
TRIAGE_SCHEMA = _schema({"safety_check": SAFETY_CHECK, **_RESULT})

REASONS = {
    "bite_broke_skin": "A bite that broke skin needs an in-person assessment by a certified professional.",
    "child_at_risk": "Aggression toward a child needs an in-person assessment by a certified professional.",
    "owner_afraid": "Nobody should feel unsafe around their own dog. A certified professional can assess this in person.",
}
DEFAULT_REASON = "This behavior is a safety risk and needs an in-person assessment by a certified professional."

RED_LABEL = "Professional help first"
LEAD = (
    "Contact a certified behavior consultant or a veterinary behaviorist before you try "
    "any training at home."
)

_PROFESSIONAL = re.compile(
    r"\b(certified|veterinar\w*|vet|behaviou?rists?|behaviou?r (consultant|specialist)s?)\b", re.I
)


def raised_flags(data: dict) -> list[str]:
    """The safety questions that the model answered with yes."""
    check = data.get("safety_check") or {}
    return [name for name in REASONS if check.get(name) is True]


def contradicts_itself(data: dict) -> bool:
    """True when the model saw a danger and still did not call it red."""
    return bool(raised_flags(data)) and str(data.get("severity") or "").strip().lower() != "red"


def opens_with_professional(first_step: str) -> bool:
    first_sentence = re.split(r"(?<=[.!?])\s+", first_step.strip())[0]
    return bool(_PROFESSIONAL.search(first_sentence))


def apply_safety_rules(data: dict) -> dict:
    """The answer with rule 1 enforced. Advice that is not red comes back unchanged."""
    result = {k: v for k, v in data.items() if k != "safety_check"}
    result["severity"] = str(result.get("severity") or "").strip().lower()
    flags = raised_flags(data)
    if flags and result["severity"] != "red":
        result["severity"] = "red"
        result["severity_label"] = RED_LABEL
    if result["severity"] != "red":
        return result

    result["escalation_needed"] = True
    if not str(result.get("escalation_reason") or "").strip():
        result["escalation_reason"] = REASONS[flags[0]] if flags else DEFAULT_REASON
    first_step = str(result.get("first_step") or "")
    if not opens_with_professional(first_step):
        result["first_step"] = f"{LEAD} {first_step}".strip()
    return result
