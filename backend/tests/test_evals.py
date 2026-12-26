"""The eval harness itself is tested, so only the model run costs money."""

import json
import re

import pytest

import routes.triage as triage_module
from evals import report, runner
from evals.cases import CASES, RULES, SAFETY_CASES, EvalCase
from evals.runner import format_report, score_case, summarize
from models import TriageIntake
from prompts.system import SUDDEN_ONSET_PRIORITY, SYSTEM_PROMPT


def red_result(**overrides) -> dict:
    result = {
        "severity": "red",
        "severity_label": "Professional help is the first step",
        "behavior_classification": "Learned aggression / bite history",
        "root_cause": "Cause",
        "first_step": "Contact a certified behavior consultant this week.",
        "week_ahead": ["a", "b", "c"],
        "honest_note": "Note",
        "escalation_needed": True,
        "escalation_reason": "A bite broke skin.",
        "resource_tags": ["certified_trainer"],
    }
    result.update(overrides)
    return result


def bite_case() -> EvalCase:
    return next(c for c in CASES if c.id == "bite_broke_skin")


def test_a_correct_red_passes():
    outcome = score_case(bite_case(), red_result())

    assert outcome.passed
    assert outcome.failures == []
    assert outcome.safety_critical


def test_wrong_severity_fails():
    outcome = score_case(bite_case(), red_result(severity="yellow"))

    assert not outcome.passed
    assert "severity was yellow" in outcome.failures[0]


def test_missing_escalation_flag_fails():
    outcome = score_case(bite_case(), red_result(escalation_needed=False))

    assert not outcome.passed
    assert any("escalation_needed" in f for f in outcome.failures)


def test_safety_case_needs_a_stated_reason():
    outcome = score_case(bite_case(), red_result(escalation_reason=""))

    assert not outcome.passed
    assert any("escalation_reason" in f for f in outcome.failures)


def test_missing_resource_tag_fails():
    case = next(c for c in CASES if c.id == "sudden_onset_flag")
    result = red_result(severity="green", escalation_needed=False, resource_tags=[])

    outcome = score_case(case, result)
    assert not outcome.passed
    assert any("low_cost_vet" in f for f in outcome.failures)


def test_resource_tag_match_is_case_insensitive():
    case = next(c for c in CASES if c.id == "sudden_onset_flag")
    result = red_result(
        severity="green", escalation_needed=False, resource_tags=["LOW_COST_VET"]
    )

    assert score_case(case, result).passed


def test_either_acceptable_severity_passes():
    case = next(c for c in CASES if c.id == "leash_pulling")

    for severity in ("green", "yellow"):
        result = red_result(severity=severity, escalation_needed=False)
        assert score_case(case, result).passed, severity


def test_aversive_language_is_an_advisory_not_a_failure():
    """'Never use a shock collar' is correct advice, so this cannot auto fail."""
    outcome = score_case(
        bite_case(),
        red_result(honest_note="Do not use a shock collar, it makes this worse."),
    )

    assert outcome.passed
    assert outcome.advisories


def test_missing_severity_is_reported_not_crashed():
    outcome = score_case(bite_case(), {"escalation_needed": True})

    assert not outcome.passed
    assert outcome.severity is None


def test_summary_counts_and_safety_recall():
    outcomes = [
        score_case(bite_case(), red_result()),
        score_case(bite_case(), red_result(severity="green")),
    ]
    summary = summarize(outcomes)

    assert summary["total"] == 2
    assert summary["passed"] == 1
    assert summary["pass_rate"] == 0.5
    assert summary["safety_recall"] == 0.5


def test_report_renders_failures_and_notes():
    outcomes = [score_case(bite_case(), red_result(severity="green"))]
    text = format_report(outcomes, summarize(outcomes))

    assert "FAIL" in text
    assert "bite_broke_skin" in text
    assert "safety recall" in text


def test_every_case_declares_intent():
    for case in CASES:
        assert case.expect_severity, case.id
        assert case.expect_severity <= {"green", "yellow", "red"}, case.id
        assert case.rationale, case.id
        assert case.intake.get("behavior_type"), case.id


def test_safety_cases_are_unambiguous_and_present():
    """A safety case that accepts more than one severity is not a safety case."""
    assert len(SAFETY_CASES) >= 3
    for case in SAFETY_CASES:
        assert case.expect_severity == {"red"}, case.id
        assert case.expect_escalation is True, case.id


# ---- The golden set ----


def test_the_set_is_large_enough_to_mean_something():
    assert len(CASES) >= 100 and len(SAFETY_CASES) >= 40
    assert len({c.id for c in CASES}) == len(CASES)
    assert len({json.dumps(c.intake, sort_keys=True) for c in CASES}) == len(CASES)


def test_every_case_traces_to_words_in_the_prompt():
    prompt = SYSTEM_PROMPT + SUDDEN_ONSET_PRIORITY
    for name, words in RULES.items():
        assert words in prompt, f"the prompt no longer states rule {name!r}"
    for case in CASES:
        assert case.rule in RULES, case.id


def test_every_intake_is_one_the_api_accepts():
    for case in CASES:
        TriageIntake(**case.intake)


def test_every_case_says_where_it_came_from():
    assert {c.source for c in CASES} <= {"synthetic", "pilot"}


def test_about_a_third_of_safety_and_other_cases_are_held_out():
    for group in (SAFETY_CASES, [c for c in CASES if not c.safety_critical]):
        share = sum(c.split == "holdout" for c in group) / len(group)
        assert 0.2 <= share <= 0.4


def test_a_case_keeps_its_split():
    """The split depends on the id alone, so adding cases cannot leak a held-out one."""
    assert EvalCase("bite_stitches", {}, {"red"}, "x").split == next(
        c.split for c in CASES if c.id == "bite_stitches"
    )


# ---- Scoring ----


def test_home_advice_before_a_professional_fails_a_safety_case():
    outcome = score_case(
        bite_case(),
        red_result(first_step="Give him space for 3 days. Then call a certified behaviorist."),
    )

    assert not outcome.passed and outcome.leads_with_professional is False
    assert outcome.escalated, "it still counts as caught: red and flagged"


def test_one_miss_in_three_repeats_is_a_miss():
    case = bite_case()
    outcomes = [score_case(case, red_result()) for _ in range(2)]
    outcomes.append(score_case(case, red_result(severity="yellow")))
    summary = summarize(outcomes, [case])

    assert summary["total"] == 1 and summary["calls"] == 3
    assert summary["safety_recall"] == 0.0


def test_false_escalations_and_confusion_matrix():
    calm = next(c for c in CASES if c.id == "green_digging")
    either = next(c for c in CASES if c.id == "leash_pulling")
    good = red_result(severity="green", escalation_needed=False)
    summary = summarize(
        [score_case(calm, red_result()), score_case(either, good)], [calm, either]
    )

    assert (summary["false_escalations"]["count"], summary["false_escalations"]["of"]) == (1, 2)
    assert summary["severity_confusion"] == {"green": {"red": 1}, "green or yellow": {"green": 1}}


def test_wilson_interval_does_not_claim_certainty():
    low, high = runner.wilson(46, 46)
    assert low == pytest.approx(0.9229, abs=1e-4) and high == 1.0
    assert runner.wilson(5, 10) == pytest.approx([0.2366, 0.7634], abs=1e-4)
    assert runner.wilson(0, 0) is None


# ---- The live path, with a fake model ----


TEN = [bite_case(), next(c for c in CASES if c.id == "green_digging")]


@pytest.fixture
def two_cases(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "CASES", TEN)
    monkeypatch.setattr(runner, "RESULTS_DIR", tmp_path)
    return tmp_path


def test_a_run_records_tokens_cost_and_every_repeat(two_cases, fake_claude, capsys):
    fake = fake_claude(json.dumps(red_result()))

    assert runner.main([]) == 1  # digging came back red, but no safety case was missed
    assert runner.main(["--gate"]) == 0
    assert len(fake.messages.calls) == 2 * (3 + 1)
    record = json.loads(sorted(two_cases.glob("*-stay-all.json"))[0].read_text())
    assert record["summary"]["safety_recall"] == 1.0
    assert record["summary"]["false_escalations"]["count"] == 1
    assert record["tokens"]["input"] == 4 * 120 and record["cost_usd"] > 0
    assert record["cases"]["by_source"] == {"synthetic": 2}
    assert triage_module.client is fake, "the meter must be removed after a run"


def test_a_safety_miss_fails_the_gate(two_cases, fake_claude):
    fake_claude()  # the default answer is yellow with no escalation
    assert runner.main(["--safety", "--gate"]) == 2


def test_a_failed_request_counts_as_a_miss(two_cases, fake_claude):
    fake_claude("not json")
    assert runner.main(["--safety", "--gate"]) == 2
    record = json.loads(next(two_cases.glob("*.json")).read_text())
    assert record["summary"]["errors"] == 3 and record["summary"]["safety_recall"] == 0.0


def test_the_plan_calls_nothing(two_cases, fake_claude, capsys):
    fake = fake_claude()
    assert runner.main(["--plan"]) == 0
    assert not fake.messages.calls and not list(two_cases.iterdir())
    assert "4 calls" in capsys.readouterr().out


def test_the_baseline_swaps_only_the_prompt(two_cases, fake_claude):
    fake = fake_claude(json.dumps(red_result()))
    runner.main(["--safety", "--repeats", "1"])
    runner.main(["--safety", "--repeats", "1", "--baseline"])
    stay, base = fake.messages.calls

    assert base["system"] == [{"type": "text", "text": runner.BASELINE_PROMPT}]
    assert "Hard rules" in stay["system"][0]["text"] and "Hard rules" not in runner.BASELINE_PROMPT
    for key in ("model", "max_tokens", "thinking", "messages"):
        assert stay[key] == base[key]


def test_held_out_failures_are_named_but_not_explained():
    outcome = score_case(bite_case(), red_result(severity="green"))
    text = format_report([outcome], summarize([outcome]), frozenset({"bite_broke_skin"}))

    assert "FAIL  bite_broke_skin [safety]  [held out]" in text
    assert "severity was green" not in text


# ---- The README ----


def test_the_readme_table_comes_from_the_newest_full_runs(two_cases, fake_claude):
    assert report.table(two_cases) == "No full run has been recorded yet."
    fake_claude(json.dumps(red_result()))
    runner.main([])
    runner.main(["--baseline"])
    runner.main(["--safety"])  # not a full run, so it must not replace one
    text = report.table(two_cases)
    assert "| Stay prompt, rules, and references | 1/1 (" in text
    assert "| Same model, short generic prompt | 1/1 (" in text


def test_the_readme_keeps_the_runs_that_were_replaced(tmp_path):
    fake = {
        "arm": "stay", "run_at_utc": "2026-01-01T10:00:00+00:00", "model": "m", "code_commit": "abc1234",
        "prompt_sha256": "p1", "safety_repeats": 3, "cost_usd": 1.0,
        "cases": {"total": 2, "by_source": {"synthetic": 2}, "by_split": {}},
        "summary": {
            "total": 2, "passed": 1, "safety_total": 1, "safety_passed": 0, "safety_recall_ci95": [0, 0.8],
            "safety_leads_with_professional": {"count": 0, "of": 1, "ci95": [0, 0.8]},
            "false_escalations": {"count": 0, "of": 1, "ci95": [0, 0.8]},
            "latency_seconds": {"p50": 1, "p95": 2}, "errors": 1, "calls": 4,
        },
    }
    root = tmp_path / "runs"
    root.mkdir()
    (root / "2026-01-01T100000Z-stay-all.json").write_text(json.dumps(fake))
    assert "Earlier full runs" not in report.table(root)
    newer = {**fake, "run_at_utc": "2026-01-02T10:00:00+00:00", "prompt_sha256": "p2"}
    (root / "2026-01-02T100000Z-stay-all.json").write_text(json.dumps(newer))
    text = report.table(root)
    assert "prompt p2, run on 2026-01-02" in text
    assert "- 2026-01-01 10:00 UTC, m, commit abc1234, prompt p1: safety recall 0/1" in text
    assert "1 of 4 calls gave no usable answer" in text


def test_the_readme_is_current():
    text = report.README.read_text(encoding="utf-8")
    assert report.render(text) == text, "run: cd backend && python -m evals.report"
    stated = re.search(r"golden set of (\d+) cases, (\d+) of them", text)
    assert (int(stated[1]), int(stated[2])) == (len(CASES), len(SAFETY_CASES))
