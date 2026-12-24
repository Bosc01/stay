# Check-in emails

Owners who leave an email get two check-ins. Both use one-tap links that open `/checkin/:sessionId`.

| Email | Due | Marked sent in | Answer stored in |
|---|---|---|---|
| Day 7 | `follow_up_7_day_at` | `follow_up_sent` | `dog_still_home`, `week1_improvement_score` |
| Day 30 | `follow_up_send_at` | `follow_up_30_day_sent` | `dog_still_home_30_day`, `answered_30_day_at` |

The day 30 answer has its own column so that it never overwrites the day 7 one.

## Turn on the day 30 email

1. Run `backend/sql/triage_sessions_30_day_checkin.sql` in the Supabase SQL editor.
2. Deploy the backend and the frontend. The reply page needs both.
3. Do a dry run. It sends nothing and returns the number of owners who would get the email:

   ```bash
   curl -X POST "$API_URL/admin/send-checkins?day=30&dry_run=true" -H "X-Admin-Password: $ADMIN_PASSWORD"
   ```

4. Run the same command without `dry_run=true`, once a day. Leave out `day=30` for the day 7 email.

Only owners who came due in the last 14 days get either email, so a run after a long pause does not write to people from months ago. An email is marked sent only after Resend confirms it.

## Read the numbers

```bash
cd backend && python -m scripts.pilot_metrics --internal you@example.edu
```

The script only reads, and prints totals with no names or emails. Pass your own and your teammates' addresses to `--internal` so that they are left out.
