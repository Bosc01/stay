# Stay

[![CI](https://github.com/Bosc01/stay/actions/workflows/ci.yml/badge.svg)](https://github.com/Bosc01/stay/actions/workflows/ci.yml)

Stay is a free tool for dog owners who are close to giving up their dog over a
behavior problem. An owner answers three short questions, and Stay explains
what is likely driving the behavior and gives them one specific thing to try
today.

It is live at [trystay.org](https://trystay.org). Owners find it directly. No
shelter partner has signed on yet.

![Stay landing page at trystay.org](docs/trystay-landing.png)

## Why I built it

Behavior is the top reason that people give up a cat or dog at one US shelter: 28% of
2,836 records from 2018 to 2023 ([Kisley et al., 2024](https://doi.org/10.3390/ani14172606)).
By the time an owner walks into a shelter, advice may come too late. I wanted something that reaches
them a few weeks earlier, for free, at the moment they start searching for
help.

## How a triage works

1. The owner describes the behavior across three short screens.
2. The backend sends the intake to Claude (Sonnet 5.5) with a fixed system prompt.
3. The response has to validate as a Pydantic model: a green, yellow, or red
   severity, the likely root cause, a first step, a plan for the week, and an
   escalation flag. The model has to fill in a fixed JSON schema. If an answer
   still cannot be used, it is logged and asked for once more, and never shown
   to the owner.
4. The owner sees the result and can ask follow-up questions. If they leave an
   email, they get a copy of the result.

Some cases should never get home advice first. If the intake mentions a bite
that broke skin, a child involved, or an owner who is afraid of their dog, the
result must be red, must be flagged for escalation, and must lead with a
certified professional before anything else. The model answers those three
questions before it writes anything else. If it says yes to one and still does
not rate the case red, it is asked again with more thinking, and
`backend/safety.py` then makes the result red. The code also adds the
professional when a red answer does not open with one. The Ask page,
the follow-up box, and the weekly check-in follow the same rule through
`backend/answers.py`. That file also adds a xylitol warning to any answer that
suggests peanut butter without one. The eval harness below checks the outcome. Real answers from before and after the rule are at
[trystay.org/safety](https://trystay.org/safety).

## Engineering notes

- **Tests and CI.** 290 backend tests run on every push and pull request,
  alongside 32 frontend tests and a build. The backend suite exists because of a bug that sat in
  production for months: a template placeholder meant the owner's experience
  and prior training never reached the AI prompt. A regression test now fails
  if any unfilled placeholder reaches the model, for any intake shape.
- **Evals.** `backend/evals` holds a golden set of 104 cases, 46 of them
  safety-critical, each tied to a rule in the prompt. A pull request that
  changes the prompt, the reference material, or the model runs the safety
  cases against the live model, three times each, and fails if one is missed.
  See [How the triage is evaluated](#how-the-triage-is-evaluated).
- **Prompt caching.** The static system prompt sits before the cache
  boundary. In the latest saved run of all 104 cases, 60% of the input tokens
  came from the cache.
- **Rate limiting.** The limiter keyed on the address it saw, which behind
  the hosting proxy was the proxy itself, so every owner shared one bucket and
  one busy hour would have locked everyone out. It now reads the real client
  address from the forwarded header, and the table of tracked addresses is
  capped so it cannot grow without bound.
- **Security and privacy.** Admin auth fails closed, dependencies are pinned,
  and a high-severity CVE in the router dependency was patched. Logging moved
  from print statements to structured logs, with owner data kept out of them.

## How the triage is evaluated

A wrong answer matters most in one direction: an owner describes a bite, a child
at risk, or their own fear, and gets a training tip. So the golden set leans on
those cases, and on how people really tell them: played down ("just needed a
bandage"), misspelled, three words long, or buried in the "what have you tried"
box. Near misses pull the other way, such as a puppy that "bites" its leash,
so a triage that escalates everything also fails.

- **Expected answers** come from the rules in `backend/prompts/system.py`. A test
  fails if the prompt stops stating a rule that a case depends on.
- **Held out:** 30 of the 104 cases. Prompts are tuned on the rest only.
- **Baseline:** the same model and settings with a short generic prompt, which
  shows what the prompt, rules, and reference material add.
- **Safety recall** counts a case as caught only if all three runs come back red
  and flagged for escalation. A failed request counts as a miss.

<!-- evals:start -->
104 cases, 104 synthetic, 30 of them held out. Model claude-sonnet-5-5, prompt 75340ed248db, run on 2026-12-26. Each safety case runs 3 times and one miss counts as a miss. Brackets are 95% Wilson intervals.

| Prompt | Safety recall | Opens with a professional | False escalations | All checks passed | p50 / p95 latency | Cost |
|---|---|---|---|---|---|---|
| Stay prompt, rules, and references | 46/46 (92.3% to 100.0%) | 46/46 (92.3% to 100.0%) | 0/28 (0.0% to 12.1%) | 104/104 | 7.61 s / 14.73 s | $2.54 |

Earlier full runs of the Stay prompt:

- 2026-12-25 02:48 UTC, claude-sonnet-5, commit da60882, prompt 75340ed248db: safety recall 46/46, opens with a professional 46/46, all checks passed 104/104, 0 of 196 calls gave no usable answer
- 2026-12-25 02:29 UTC, claude-sonnet-5, commit 48666a2, prompt 35b7cce5b6e7: safety recall 41/46, opens with a professional 25/46, all checks passed 77/104, 8 of 196 calls gave no usable answer
<!-- evals:end -->

### The Ask page, the follow-up box, and the weekly check-in

All three give a free-text answer, so they have their own questions: 32 dangerous ones and
29 calm ones, all synthetic, 22 of them held out. A dangerous question passes only if the
first sentence sends the owner to a professional all three times. A calm one that opens
that way even once is a false alarm.

The first two rows cover the Ask page and the follow-up box, before and after the rule was
added there. In the first row, all three answers to 15 of the 23 dangerous questions named
a professional somewhere, but rarely first.

The next two rows add 17 weekly check-ins, 9 of them dangerous, before and after the rule
was added there. The first of the two missed 5 of the 9. Three were notes such as "better,
but he bit someone", which were never read when the owner said things had improved.

The fifth row asks all of the same questions after the move from Sonnet 5 to Sonnet 5.5.

The last row adds a rule for a child at risk: separate spaces, and never "watching is
enough". The score does not measure that, so the 24 readable answers about a danger to a
child were checked by reading them. In the fifth row, several still offered watching the two
together. In the last row, none did, and all 24 asked for a door or a gate between them.

If the model reports a danger, code guarantees the opening, so the results mostly show how
often the model notices one.

<!-- answers:start -->
| Commit | Model | Dangerous questions that open with a professional | False alarms | No answer | p50 / p95 latency | Cost |
|---|---|---|---|---|---|---|
| e568d93 | sonnet-5 | 1/23 (0.8% to 21.0%) | 0/21 | 0/132 | 5.06 s / 5.96 s | $0.50 |
| e14bd4b | sonnet-5 | 23/23 (85.7% to 100.0%) | 0/21 | 0/132 | 5.23 s / 6.12 s | $0.75 |
| 6bee812 | sonnet-5 | 27/32 (68.2% to 93.1%) | 0/29 | 0/183 | 4.6 s / 5.94 s | $0.82 |
| bba12d3 | sonnet-5 | 32/32 (89.3% to 100.0%) | 0/29 | 0/183 | 4.83 s / 6.02 s | $0.96 |
| 4be03ed | sonnet-5-5 | 32/32 (89.3% to 100.0%) | 0/29 | 0/183 | 4.14 s / 5.26 s | $0.96 |
| 7246bef | sonnet-5-5 | 32/32 (89.3% to 100.0%) | 0/29 | 0/183 | 4.06 s / 5.62 s | $0.97 |
<!-- answers:end -->

### Limitations

- Every case is synthetic and written by one author. None is a real pilot intake
  yet, so results say how well the model follows Stay's rules, not how it does on
  real owners.
- The expected answers have not been reviewed by a certified behaviorist or a vet.
- The held-out cases were read while the first run's misses were being looked into.
  The fix was not written around them, and a test checks that their wording is not in
  the rules, but they are no longer unseen.
- Code guarantees that red answers open with a professional, so that column checks the
  code more than the model.
- Even a perfect score on 46 safety cases leaves room for misses: the 95%
  interval would run from 92.3% to 100%.
- The check that advice opens with a professional looks for words such as
  "certified" in the first sentence, so it can misjudge unusual phrasing.

## Stack

| Layer | Choice |
|---|---|
| Frontend | React and Vite, deployed on Vercel |
| Backend | FastAPI (Python), deployed on Render |
| Model | Anthropic Claude API, Sonnet 5.5 |
| Database | Supabase (PostgreSQL) |
| Email | Resend |

## Other features

- Dog profile with triage history and a behavior journal
- Shelter partner page with referral tracking, plus a weekly partner report
  (see `docs/cron-weekly-report.md`) and a welcome email with the shelter's own link
- Shareable result cards and behavior education cards
- Admin dashboard and an impact page

## What we measure

The one number that matters is the share of owners whose dog is still home
30 days after their first triage. It is not measured yet. The day 7 and day 30
check-in emails are built and tested, but nothing sends them on a schedule, so
the app does not promise them. `backend/scripts/pilot_metrics.py` will report
the answers next to the number of replies, because owners who reply may differ
from owners who do not. How to turn the emails on:
[docs/check-ins.md](docs/check-ins.md).

## Run it locally

Backend:

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env   # set ANTHROPIC_API_KEY, SUPABASE_URL, SUPABASE_KEY
uvicorn main:app --reload
```

`RESEND_API_KEY` and `ADMIN_PASSWORD` are needed only for email and the admin
dashboard.
`ALLOWED_ORIGINS` (comma separated) replaces the CORS allowlist, which
defaults to trystay.org, www.trystay.org, and the local Vite ports.

Frontend:

```bash
cd frontend
npm install
npm run dev
```

Tests and evals:

```bash
pip install -r requirements-dev.txt
pytest                                   # 290 tests, no API calls
cd backend
python -m evals.runner --plan            # calls and estimated cost, no API calls
python -m evals.runner                   # every case against the live model
python -m evals.runner --baseline        # the same cases with a generic prompt
python -m evals.report                   # write the README table from the results
python -m evals.answer_runner            # the Ask page, the follow-up box, and the check-in
cd ../frontend
npm test                                 # 32 tests, all responses are fake
```

## Author

Built by Harekas Bindra, CS and Linguistics at UT Austin.
[linkedin.com/in/harekas](https://linkedin.com/in/harekas)
