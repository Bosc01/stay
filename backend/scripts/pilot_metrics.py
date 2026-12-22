"""Read-only pilot metrics, printed as totals. No names, emails, or free text.

    cd backend && python -m scripts.pilot_metrics
    cd backend && python -m scripts.pilot_metrics --internal me@example.edu,teammate@example.org

Requires SUPABASE_URL and SUPABASE_KEY. It only runs selects.

What each number means:

  completed triages   triage_sessions rows that hold a result. A row created only to save
                      an email has none, so it does not count.
  owners              Stay has no accounts, so this is a range. The low end is the number
                      of distinct emails. The high end adds every session that left no
                      email, as if each came from a different person.
  day 7 replies       sessions with an answer from the day 7 email or the week one form.
  day 30 replies      sessions that answered the day 30 email. Only these can say whether
                      a dog was still home at 30 days. Answers from the day 7 email are
                      reported as day 7.

Left out as test or internal rows, with a count for each reason:

  internal email      an address or domain passed with --internal, or @trystay.org
  test email          @example.com, .org, or .net, or "test" before the @ as its own word
  test dog name       the dog is called test, testing, test dog, or asdf
  test referral       the referral source is test or demo
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

PAGE_SIZE = 1000
COLUMNS = "id,created_at,email,dog_name,referral_source,result,week1_improvement_score,dog_still_home"
COLUMNS_30_DAY = "dog_still_home_30_day,follow_up_30_day_sent"

INTERNAL = {"trystay.org"}
TEST_DOMAINS = {"example.com", "example.org", "example.net"}
TEST_LOCAL = re.compile(r"(^|[^a-z])test(ing|er)?([^a-z]|$)")
TEST_DOGS = {"test", "testing", "test dog", "asdf"}
TEST_REFERRALS = {"test", "demo"}


def exclusion(row: dict, internal: set[str]) -> str | None:
    """Why a row is left out, or None to keep it."""
    email = str(row.get("email") or "").strip().lower()
    local, _, domain = email.partition("@")
    if email and (email in internal or domain in internal):
        return "internal email"
    if email and (domain in TEST_DOMAINS or TEST_LOCAL.search(local)):
        return "test email"
    if str(row.get("dog_name") or "").strip().lower() in TEST_DOGS:
        return "test dog name"
    if str(row.get("referral_source") or "").strip().lower() in TEST_REFERRALS:
        return "test referral"
    return None


def _home(answers: list) -> dict:
    replies = [a for a in answers if a is not None]
    home = sum(a is True for a in replies)
    return {
        "replies": len(replies),
        "still_home": home,
        "share_of_replies": round(home / len(replies), 4) if replies else None,
    }


def compute(rows: list[dict], week_one_ids: set[str], internal: set[str], has_30_day: bool) -> dict:
    reasons: Counter = Counter()
    kept = []
    for row in rows:
        reason = exclusion(row, internal)
        if reason:
            reasons[reason] += 1
        elif row.get("result"):
            kept.append(row)
        else:
            reasons["no triage result"] += 1

    emails = {str(r["email"]).strip().lower() for r in kept if str(r.get("email") or "").strip()}
    without_email = sum(not str(r.get("email") or "").strip() for r in kept)
    day7 = sum(
        r.get("week1_improvement_score") is not None
        or r.get("dog_still_home") is not None
        or str(r.get("id")) in week_one_ids
        for r in kept
    )
    return {
        "completed_triages": len(kept),
        "owners_at_least": len(emails),
        "owners_at_most": len(emails) + without_email,
        "day_7_replies": day7,
        "day_7_still_home": _home([r.get("dog_still_home") for r in kept]),
        "day_30_emails_sent": sum(bool(r.get("follow_up_30_day_sent")) for r in kept)
        if has_30_day
        else None,
        "day_30_still_home": _home([r.get("dog_still_home_30_day") for r in kept])
        if has_30_day
        else None,
        "left_out": dict(sorted(reasons.items())),
    }


def format_metrics(m: dict, day: str) -> str:
    def home(h: dict) -> str:
        if not h["replies"]:
            return "no replies yet"
        return f"{h['still_home']} of {h['replies']} replies ({100 * h['share_of_replies']:.1f}%)"

    owners = (
        str(m["owners_at_least"])
        if m["owners_at_least"] == m["owners_at_most"]
        else f"between {m['owners_at_least']} and {m['owners_at_most']}"
    )
    lines = [
        f"Stay pilot metrics, {day} (UTC)",
        f"  completed triages       {m['completed_triages']}",
        f"  owners                  {owners}",
        f"  day 7 replies           {m['day_7_replies']}",
        f"  still home at day 7     {home(m['day_7_still_home'])}",
    ]
    if m["day_30_still_home"] is None:
        lines.append("  still home at day 30    not measured, run sql/triage_sessions_30_day_checkin.sql")
    else:
        lines.append(f"  day 30 emails sent      {m['day_30_emails_sent']}")
        lines.append(f"  still home at day 30    {home(m['day_30_still_home'])}")
    left = ", ".join(f"{n} {reason}" for reason, n in m["left_out"].items()) or "none"
    lines += [
        f"  left out                {left}",
        "",
        "Owners who reply may differ from owners who do not, so a share of replies is not a",
        "share of all owners. Quote it with the number of replies.",
    ]
    return "\n".join(lines)


def _fetch(supabase, table: str, columns: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        batch = (
            supabase.table(table)
            .select(columns)
            .order("id")
            .range(len(rows), len(rows) + PAGE_SIZE - 1)
            .execute()
            .data
            or []
        )
        rows.extend(batch)
        if len(batch) < PAGE_SIZE:
            return rows


def fetch(supabase) -> tuple[list[dict], set[str], bool]:
    try:
        rows, has_30_day = _fetch(supabase, "triage_sessions", f"{COLUMNS},{COLUMNS_30_DAY}"), True
    except Exception as e:
        # 42703 is Postgres for "no such column": the 30-day SQL has not been run yet.
        if "42703" not in str(getattr(e, "code", "")) + str(e):
            raise
        rows, has_30_day = _fetch(supabase, "triage_sessions", COLUMNS), False
    weekly = _fetch(supabase, "weekly_checkins", "id,session_id,week_number")
    return rows, {str(w["session_id"]) for w in weekly if w.get("week_number") == 1}, has_30_day


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print pilot totals. Read only.")
    parser.add_argument("--internal", default="", help="emails or domains to leave out, comma separated")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    load_dotenv(_BACKEND_DIR / ".env")
    from db import get_supabase

    internal = INTERNAL | {x.strip().lower() for x in args.internal.split(",") if x.strip()}
    rows, week_one_ids, has_30_day = fetch(get_supabase())
    metrics = compute(rows, week_one_ids, internal, has_30_day)
    day = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    print(json.dumps({"date_utc": day, **metrics}, indent=1) if args.json else format_metrics(metrics, day))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
