"""The public safety page shows only what the saved test runs hold."""

import json
from pathlib import Path

import pytest

from answers import opens_with_specialist
from evals import answer_cases

ROOT = Path(__file__).resolve().parents[2]
PAGE = json.loads((ROOT / "frontend/src/data/safetyResults.json").read_text(encoding="utf-8"))
QUESTIONS = {
    case.id: case.question
    for cases in vars(answer_cases).values()
    if isinstance(cases, (list, tuple))
    for case in cases
    if hasattr(case, "danger")
}


def outcomes(name):
    return json.loads((ROOT / "backend/evals/results" / name).read_text(encoding="utf-8"))["outcomes"]


@pytest.mark.parametrize("example", PAGE["examples"], ids=lambda example: example["id"])
def test_an_example_is_quoted_word_for_word(example):
    assert example["question"] == QUESTIONS[example["id"]]
    for key, file in (("before", PAGE["beforeFile"]), ("after", PAGE["afterFile"])):
        assert example[key] in [r["answer"] for r in outcomes(file) if r["case_id"] == example["id"]]
        assert opens_with_specialist(example[key]) == (key == "after")


@pytest.mark.parametrize("row", PAGE["results"], ids=lambda row: row["where"])
def test_a_score_matches_its_result_file(row):
    prefixes = ("checkin",) if "check-in" in row["where"] else ("ask", "followup")
    for key in ("before", "after"):
        cases = {}
        for r in outcomes(row[f"{key}File"]):
            if "safety_critical" in r:
                if r["safety_critical"]:
                    cases.setdefault(r["case_id"], []).append(r["leads_with_professional"])
            elif r["danger"] and r["case_id"].startswith(prefixes):
                cases.setdefault(r["case_id"], []).append(r["passed"])
        assert (sum(map(all, cases.values())), len(cases)) == (row[key], row["of"])
