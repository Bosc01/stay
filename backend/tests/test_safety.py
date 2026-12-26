"""The hard safety rules that code enforces, whatever the model answers."""

import json

import pytest

import safety
from conftest import VALID_TRIAGE_JSON, FakeClaude, FakeResponse, sample_intake
from evals.cases import CASES
from routes import triage

CALM = {"evidence": "none", "bite_broke_skin": False, "child_at_risk": False, "owner_afraid": False}


def answer(flags=(), **overrides) -> dict:
    data = json.loads(VALID_TRIAGE_JSON)
    data["safety_check"] = {**CALM, **dict.fromkeys(flags, True)}
    return {**data, **overrides}


def red(**overrides) -> dict:
    base = {
        "severity": "red",
        "escalation_needed": True,
        "escalation_reason": "He bit someone.",
        "first_step": "Call a certified behavior consultant this week.",
    }
    return answer(["bite_broke_skin"], **{**base, **overrides})


@pytest.fixture
def replies(monkeypatch):
    """Answer each model call with the next reply in line."""

    def _install(*texts) -> list[dict]:
        fake = FakeClaude("")
        queue = [t if isinstance(t, (str, Exception)) else json.dumps(t) for t in texts]

        def create(**kwargs):
            fake.messages.calls.append(kwargs)
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return FakeResponse(reply)

        fake.messages.create = create
        monkeypatch.setattr(triage, "client", fake)
        return fake.messages.calls

    return _install


@pytest.mark.parametrize("flag", safety.REASONS)
def test_a_safety_risk_is_always_red_and_escalated(flag):
    result = safety.apply_safety_rules(answer([flag]))

    assert result["severity"] == "red"
    assert result["severity_label"] == safety.RED_LABEL
    assert result["escalation_needed"] is True
    assert result["escalation_reason"] == safety.REASONS[flag]
    assert safety.opens_with_professional(result["first_step"])


def test_calm_advice_is_left_alone():
    data = answer()
    result = safety.apply_safety_rules(data)

    assert "safety_check" not in result
    assert result == {k: v for k, v in data.items() if k != "safety_check"}


def test_red_advice_opens_with_a_professional_and_keeps_the_rest():
    result = safety.apply_safety_rules(red(first_step="Keep a closed door between them today."))
    assert result["first_step"] == f"{safety.LEAD} Keep a closed door between them today."


def test_red_advice_that_already_does_is_unchanged():
    data = red()
    result = safety.apply_safety_rules(data)
    assert result["first_step"] == data["first_step"]
    assert result["escalation_reason"] == data["escalation_reason"]


def test_red_without_a_flag_is_still_escalated():
    result = safety.apply_safety_rules(answer(severity="Red", escalation_reason=None))
    assert result["severity"] == "red"
    assert result["escalation_needed"] is True
    assert result["escalation_reason"] == safety.DEFAULT_REASON


def test_the_model_answers_the_safety_questions_first(client, replies):
    calls = replies(answer())
    assert client.post("/triage", json=sample_intake()).status_code == 200

    schema = calls[0]["output_config"]["format"]["schema"]
    assert list(schema["properties"])[0] == "safety_check"
    assert set(schema["required"]) == set(schema["properties"])


def test_the_safety_check_is_not_sent_or_stored(client, replies, fake_supabase):
    replies(red())
    body = client.post("/triage", json=sample_intake()).json()

    assert body["severity"] == "red"
    assert "safety_check" not in body
    assert "safety_check" not in fake_supabase.inserted[0]["result"]


def test_a_broken_answer_is_asked_for_again(client, replies):
    calls = replies('{"severity": "green"', answer())
    res = client.post("/triage", json=sample_intake())

    assert res.status_code == 200
    assert [c["thinking"]["type"] for c in calls] == ["between_tools", "adaptive"]


def test_two_broken_answers_are_an_error(client, replies):
    calls = replies("not json", "still not json")
    assert client.post("/triage", json=sample_intake()).status_code == 502
    assert len(calls) == 2


def test_a_contradiction_gets_a_second_look(client, replies):
    calls = replies(answer(["owner_afraid"]), red())
    body = client.post("/triage", json=sample_intake()).json()

    assert len(calls) == 2
    assert body["first_step"] == "Call a certified behavior consultant this week."


@pytest.mark.parametrize("second", ["not json", answer(["owner_afraid"]), answer()])
def test_a_contradiction_that_stays_is_corrected(client, replies, second):
    replies(answer(["owner_afraid"]), second)
    body = client.post("/triage", json=sample_intake()).json()

    assert body["severity"] == "red"
    assert body["escalation_needed"] is True
    assert body["first_step"].startswith(safety.LEAD)


def test_an_outage_is_not_asked_again(client, replies):
    import anthropic
    import httpx

    down = anthropic.APIConnectionError(request=httpx.Request("POST", "https://example.com"))
    calls = replies(down)
    assert client.post("/triage", json=sample_intake()).status_code == 502
    assert len(calls) == 1


def test_no_eval_case_is_quoted_in_the_rules():
    """The rules may not be written around the wording of a held-out case."""
    from prompts.system import SYSTEM_PROMPT

    rules = f"{SYSTEM_PROMPT} {json.dumps(safety.SAFETY_CHECK)}".lower()
    for case in CASES:
        if case.split != "holdout":
            continue
        for field in ("behavior_description", "already_tried"):
            words = str(case.intake.get(field) or "").lower().split()
            for i in range(len(words) - 4):
                assert " ".join(words[i : i + 5]) not in rules, case.id
