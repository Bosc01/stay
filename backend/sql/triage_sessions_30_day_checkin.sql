-- The 30-day check-in: whether the email went out, and what the owner answered.
-- Kept apart from dog_still_home, which holds the day 7 answer. Run in Supabase SQL
-- editor before deploying the 30-day email.
alter table public.triage_sessions
  add column if not exists follow_up_30_day_sent boolean not null default false,
  add column if not exists dog_still_home_30_day boolean,
  add column if not exists answered_30_day_at timestamptz;

comment on column public.triage_sessions.dog_still_home_30_day is 'Answer to the 30-day email; dog_still_home is the day 7 answer';
