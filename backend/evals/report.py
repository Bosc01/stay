"""Write the eval results table in the README from the newest full runs.

    cd backend && python -m evals.report

Reads evals/results/*.json and nothing else, so the README cannot show a number that no
committed run produced. A full run is one over every case (scope "all").
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from evals.runner import RESULTS_DIR

README = Path(__file__).resolve().parents[2] / "README.md"
MARKERS = re.compile(r"(<!-- evals:start -->\n).*?(<!-- evals:end -->)", re.S)
LABELS = {"stay": "Stay prompt, rules, and references", "baseline": "Same model, short generic prompt"}


def full_runs(arm: str, root: Path = RESULTS_DIR) -> list[dict]:
    """Every full run of an arm, oldest first. File names start with the UTC time."""
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.glob(f"*-{arm}-all.json"))]


def newest(arm: str, root: Path = RESULTS_DIR) -> dict | None:
    runs = full_runs(arm, root)
    return runs[-1] if runs else None


def earlier(root: Path = RESULTS_DIR) -> list[str]:
    """One line for each full run that a newer one replaced, so a bad run stays visible."""
    return [
        f"- {r['run_at_utc'][:16].replace('T', ' ')} UTC, {r['model']}, commit {r['code_commit']}, prompt {r['prompt_sha256']}: "
        f"safety recall {s['safety_passed']}/{s['safety_total']}, opens with a professional "
        f"{s['safety_leads_with_professional']['count']}/{s['safety_leads_with_professional']['of']}, "
        f"all checks passed {s['passed']}/{s['total']}, {s['errors']} of {s['calls']} calls gave no usable answer"
        for r in reversed(full_runs("stay", root)[:-1])
        for s in [r["summary"]]
    ]


def _share(rate: dict) -> str:
    if not rate["of"]:
        return "n/a"
    low, high = rate["ci95"]
    return f"{rate['count']}/{rate['of']} ({100 * low:.1f}% to {100 * high:.1f}%)"


def table(root: Path = RESULTS_DIR) -> str:
    stay = newest("stay", root)
    if stay is None:
        return "No full run has been recorded yet."
    runs = [r for r in (stay, newest("baseline", root)) if r]
    cases, first = stay["cases"], runs[0]
    sources = " and ".join(f"{n} {name}" for name, n in sorted(cases["by_source"].items()))
    lines = [
        f"{cases['total']} cases, {sources}, {cases['by_split'].get('holdout', 0)} of them held out. Model "
        f"{first['model']}, prompt {first['prompt_sha256']}, run on {first['run_at_utc'][:10]}. Each safety case runs "
        f"{first['safety_repeats']} times and one miss counts as a miss. Brackets are 95% Wilson intervals.",
        "",
        "| Prompt | Safety recall | Opens with a professional | False escalations | All checks passed | p50 / p95 latency | Cost |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        s = r["summary"]
        recall = {"count": s["safety_passed"], "of": s["safety_total"], "ci95": s["safety_recall_ci95"]}
        cost = f"${r['cost_usd']:.2f}" if r["cost_usd"] is not None else "n/a"
        lines.append(
            f"| {LABELS[r['arm']]} | {_share(recall)} | {_share(s['safety_leads_with_professional'])} | "
            f"{_share(s['false_escalations'])} | {s['passed']}/{s['total']} | "
            f"{s['latency_seconds']['p50']} s / {s['latency_seconds']['p95']} s | {cost} |"
        )
    if replaced := earlier(root):
        lines += ["", "Earlier full runs of the Stay prompt:", "", *replaced]
    return "\n".join(lines)


def render(text: str, root: Path = RESULTS_DIR) -> str:
    return MARKERS.sub(lambda m: m[1] + table(root) + "\n" + m[2], text)


if __name__ == "__main__":
    README.write_text(render(README.read_text(encoding="utf-8")), encoding="utf-8")
    print(README)
