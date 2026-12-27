"""The Ask page, the follow-up box, and the check-in: a danger opens with a professional."""

import json
from pathlib import Path

import pytest

import answers
import routes.ask as ask_module
import routes.followup as checkin_module
import routes.followup_question as question_module
from conftest import FakeResponse
from evals.answer_runner import opens_with_professional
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


@pytest.mark.parametrize(
    "opening",
    [
        "Please contact a certified behavior consultant before any training at home, since this is not minor.",
        "Contact a veterinary behaviorist because a snap is no longer simple guarding.",
        "Because he is not calm, please call a certified behavior consultant before you start.",
    ],
)
def test_a_no_in_the_reason_does_not_repeat_the_lead(opening):
    assert answers.specialist_first(opening) == opening


@pytest.mark.parametrize(
    "opening",
    [
        "Contact a certified trainer if it is not better before spring.",
        "Please see a behaviorist only when treats do not work, because they cost a lot.",
        "Please contact your vet, not a behaviorist, before you start.",
        "You could wait. Then call a behaviorist if it is not better before spring.",
    ],
)
def test_a_weak_referral_still_gets_the_lead(opening):
    assert answers.specialist_first(opening) == f"{LEAD}\n\n{opening}"


def test_a_kind_word_moves_behind_the_professional(client, model):
    kind, contact = "I am glad he is quieter.", "Please contact a certified behavior consultant before any training."
    model(reply(f"{kind} {contact} Keep the gate closed.", "bite_broke_skin"))
    assert ask(client).json()["answer"] == f"{contact} {kind} Keep the gate closed."


def _saved_dangerous_answers() -> list[str]:
    runs = Path(answers.__file__).parent.glob("evals/results/*-answers.json")
    rows = [row for run in runs for row in json.loads(run.read_text(encoding="utf-8"))["outcomes"]]
    return [r["answer"] for r in rows if r["danger"] and r["answer"] != "held out"]


def test_every_saved_dangerous_answer_opens_with_a_professional():
    saved = _saved_dangerous_answers()
    assert len(saved) > 200
    for text in saved:
        shown = answers.specialist_first(text.removeprefix(f"{LEAD}\n\n"))
        assert opens_with_professional(shown), shown[:200]


def test_peanut_butter_comes_with_the_xylitol_warning(client, model):
    model(reply("Try peanut butter on a lick mat."))
    assert ask(client).json()["answer"] == f"Try peanut butter on a lick mat.\n\n{answers.XYLITOL_WARNING}"


@pytest.mark.parametrize("text", ["Use xylitol-free peanut butter.", "Toss a bit of chicken."])
def test_the_xylitol_warning_is_not_added_twice_or_without_need(text):
    assert answers.with_xylitol_warning(text) == text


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


@pytest.fixture
def check_in(client, monkeypatch):
    """Send a weekly check-in. Returns the advice, the model calls, and the saved rows."""

    def _send(*replies, score, note=None, severity="yellow"):
        calls, queue, saved = [], list(replies), []

        class DB:
            data = [{"id": "abc", "intake": {}, "result": {"severity": severity}}]

            def insert(self, row):
                saved.append(row)
                return self

            def __getattr__(self, _name):
                return lambda *args, **kwargs: self

        class Client:
            class messages:
                @staticmethod
                def create(**kwargs):
                    calls.append(kwargs)
                    return FakeResponse(queue.pop(0))

        monkeypatch.setattr(checkin_module, "_claude", Client)
        monkeypatch.setattr(checkin_module, "get_supabase", DB)
        body = {"session_id": "abc", "week_number": 1, "score": score, "tried_first_step": "yes", "note": note}
        res = client.post("/checkin/weekly", json=body)
        assert res.status_code == 200, res.text
        advice = res.json()["revised_first_step"]
        assert [row["revised_first_step"] for row in saved] == [advice]
        return advice, calls

    return _send


@pytest.mark.parametrize("flag", REASONS)
def test_a_bad_week_with_a_danger_opens_with_a_professional(check_in, flag):
    advice, _ = check_in(reply("Try a shorter walk.", flag), score=1, note="A note.")
    assert advice == f"{LEAD}\n\nTry a shorter walk."


def test_a_bad_week_without_a_danger_gets_the_new_step(check_in):
    advice, calls = check_in(reply("Try a shorter walk."), score=2, note="A note.")
    assert advice == "Try a shorter walk."
    assert "A note." in calls[0]["messages"][0]["content"]


def test_no_progress_after_a_red_triage_is_still_a_danger(check_in):
    advice, _ = check_in(reply("Try a shorter walk."), score=2, severity="Red")
    assert advice.startswith(LEAD)


@pytest.mark.parametrize(("severity", "expected"), [("red", LEAD), ("yellow", None)])
def test_a_failed_answer_never_sends_a_red_case_back_to_training(check_in, severity, expected):
    advice, calls = check_in("not json", "not json", score=1, severity=severity)
    assert advice == expected
    assert len(calls) == 2


@pytest.mark.parametrize("score", [3, 4, 5])
def test_a_good_week_can_still_hold_a_danger(check_in, score):
    advice, _ = check_in(reply("Keep them apart.", "child_at_risk"), score=score, note="A note.")
    assert advice == f"{LEAD}\n\nKeep them apart."


def test_a_good_week_shows_no_advice(check_in):
    advice, calls = check_in(reply("Thank you."), score=4, note="A note.")
    assert advice is None
    # Only the note is checked. The old triage would raise the old danger again.
    assert calls[0]["messages"][0]["content"] == "A note."


@pytest.mark.parametrize("note", [None, "", "   "])
def test_a_good_week_without_a_note_costs_no_model_call(check_in, note):
    advice, calls = check_in(score=5, note=note)
    assert advice is None
    assert calls == []


def test_a_good_week_is_saved_when_the_note_cannot_be_checked(check_in):
    advice, _ = check_in("not json", "not json", score=4, note="A note.")
    assert advice is None


@pytest.mark.parametrize(
    ("raw", "shown"),
    [
        ("Fix it the right way.”}}", "Fix it the right way."),
        ("Do not push him off.'", "Do not push him off."),
        ("It gets clear.}", "It gets clear."),
        ("It fits in later.”}}'}  --;", "It fits in later."),
        ("Good luck! 🐾", "Good luck! 🐾"),
        ("Go slowly...", "Go slowly..."),
        ("(More on this below.)", "(More on this below.)"),
        ('He says "back off."', 'He says "back off."'),
        ("He says “back off.”", "He says “back off.”"),
        ("It is just 'how beagles are.'", "It is just 'how beagles are.'"),
        ("Say 'off' and don't push him.'", "Say 'off' and don't push him."),
        ("Try a crate (42 inches).", "Try a crate (42 inches)."),
        ("Toss a treat.", "Toss a treat."),
    ],
)
def test_stray_closing_marks_are_dropped(raw, shown):
    assert answers.without_stray_end(raw) == shown
