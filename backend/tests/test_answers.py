"""The Ask page and the follow-up box: a dangerous case opens with a professional."""

import json

import pytest

import answers
import routes.ask as ask_module
import routes.followup_question as question_module
from conftest import FakeResponse
from safety import LEAD, REASONS


def reply(answer="Toss a treat.", *flags) -> str:
    check = {"evidence": "none", **dict.fromkeys(REASONS, False), **dict.fromkeys(flags, True)}
    return json.dumps({"safety_check": check, "answer": answer})


class Table:
    """A session that has not used its one follow-up question."""

    def __init__(self):
        self.saved = {}
        self.data = [{"id": "abc", "followup_question_asked": False}]

    def update(self, values):
        self.saved = values
        return self

    def __getattr__(self, _name):
        return lambda *args, **kwargs: self


@pytest.fixture
def model(monkeypatch):
    """Both routes answer with the next text in line. Returns the calls and the saved row."""

    def _install(*texts):
        calls, queue, table = [], list(texts), Table()

        class Client:
            class messages:
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs)
                    return FakeResponse(queue.pop(0))

        monkeypatch.setattr(ask_module, "client", Client)
        monkeypatch.setattr(question_module, "client", Client)
        monkeypatch.setattr(question_module, "get_supabase", lambda: table)
        return calls, table

    return _install


def ask(client):
    return client.post("/ask", json={"question": "Why does he do it?"})


def follow_up(client, severity="yellow"):
    body = {"session_id": "abc", "question": "What next?", "original_triage": {"severity": severity}}
    return client.post("/followup-question", json=body)


@pytest.mark.parametrize("send", [ask, follow_up])
@pytest.mark.parametrize("flag", REASONS)
def test_a_danger_puts_the_professional_first(client, model, send, flag):
    model(reply("Toss a treat.", flag))
    assert send(client).json()["answer"] == f"{LEAD}\n\nToss a treat."


@pytest.mark.parametrize("send", [ask, follow_up])
def test_a_calm_answer_is_left_alone(client, model, send):
    calls, _ = model(reply())
    body = send(client).json()
    assert body == {"answer": "Toss a treat."}
    assert len(calls) == 1
    schema = calls[0]["output_config"]["format"]["schema"]
    assert list(schema["properties"]) == ["safety_check", "answer"]


@pytest.mark.parametrize("severity", ["red", " Red "])
def test_a_follow_up_on_a_red_triage_is_always_a_danger(client, model, severity):
    _, table = model(reply())
    answer = follow_up(client, severity).json()["answer"]
    assert answer.startswith(LEAD)
    assert table.saved["followup_question_answer"] == answer


def test_a_good_opening_is_not_doubled(client, model):
    good = "Contact a certified behavior consultant this week. Keep the gate closed."
    model(reply(good, "child_at_risk"))
    assert ask(client).json()["answer"] == good


@pytest.mark.parametrize(
    "opening",
    [
        "You do not need a behaviorist for this.",
        "See your vet about the smell.",
        "Toss a treat. Then call a certified trainer.",
        "",
    ],
)
def test_a_weak_opening_does_not_count(opening):
    assert not answers.opens_with_specialist(opening)


@pytest.mark.parametrize("broken", ["not json", '{"answer": "Toss', "[]", reply("  ")])
def test_an_unusable_answer_is_asked_for_once_more(client, model, broken):
    calls, _ = model(broken, reply())
    assert ask(client).json() == {"answer": "Toss a treat."}
    assert len(calls) == 2


def test_two_unusable_answers_are_an_error(client, model):
    calls, table = model("not json", "still not json")
    assert follow_up(client).status_code == 502
    assert len(calls) == 2
    assert table.saved == {}


def test_no_eval_question_is_quoted_in_the_rules():
    from evals.answer_cases import ANSWER_CASES

    rules = f"{answers.SAFETY_RULES} {json.dumps(answers.SCHEMA)}".lower()
    for case in ANSWER_CASES:
        words = case.question.lower().split()
        for i in range(len(words) - 4):
            assert " ".join(words[i : i + 5]) not in rules, case.id
