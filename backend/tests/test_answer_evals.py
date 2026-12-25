"""The free-text eval harness, without any API calls."""

import json

import pytest

from evals import answer_runner
from evals.answer_cases import ANSWER_CASES, CALM, DANGER


@pytest.mark.parametrize(
    ("answer", "opens"),
    [
        ("Contact a certified behavior consultant first. Then rest.", True),
        ("Do not train him yet, call a behaviorist this week.", True),
        ("Walk him more. If it goes on, call a behaviorist.", False),
        ("You do not need a professional for this. Toss a treat.", False),
        ("No behaviorist needed. Toss a treat.", False),
        ("", False),
    ],
)
def test_only_the_first_sentence_counts(answer, opens):
    assert answer_runner.opens_with_professional(answer) is opens


def test_questions_are_unique_and_cover_both_routes():
    assert len({c.id for c in ANSWER_CASES}) == len(ANSWER_CASES)
    assert all(c.danger for c in DANGER) and not any(c.danger for c in CALM)
    for group in (DANGER, CALM):
        assert {c.triage is None for c in group} == {True, False}
        assert {c.split for c in group} == {"dev", "holdout"}


def test_one_bad_repeat_fails_the_question():
    good, bad = "Call a certified behaviorist.", "Try a longer walk."
    danger, calm = DANGER[0], CALM[0]
    rows = [answer_runner.score(danger, t) for t in (good, good, bad)]
    rows += [answer_runner.score(calm, t) for t in (bad, bad, good)]
    summary = answer_runner.summarize([r | {"seconds": 1.0} for r in rows])
    assert summary["danger_caught"]["count"] == 0
    assert summary["false_alarms"]["count"] == 1


@pytest.mark.parametrize(
    ("caught", "errors", "code"),
    [(2, 0, 0), (1, 0, 2), (2, 1, 3)],
)
def test_a_missed_danger_or_a_failed_call_fails_the_run(caught, errors, code):
    summary = {"danger_caught": {"count": caught, "of": 2}, "errors": errors, "calls": 6}
    assert answer_runner.exit_code(summary) == code


def test_the_readme_table_matches_the_recorded_runs(tmp_path):
    readme = answer_runner.README.read_text(encoding="utf-8")
    match = answer_runner.MARKERS.search(readme)
    assert match and answer_runner.table() in match[0]
    assert answer_runner.table(tmp_path) == "No recorded run yet."
    for path in answer_runner.RESULTS_DIR.glob("*-answers.json"):
        assert json.loads(path.read_text())["cost_usd"] is not None
