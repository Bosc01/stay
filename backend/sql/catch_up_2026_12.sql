-- Brings the live database up to what the backend expects. In December 2026 it had only
-- triage_sessions, journal_entries, and stories, and no followed_up column, so no "still
-- home" answer could be saved. This only adds columns, tables, and indexes. It changes no
-- existing row and is safe to run again. Run it in the Supabase SQL editor.

begin;

-- followup.py and the check-in links set this with every answer. No script created it.
alter table public.triage_sessions
  add column if not exists followed_up boolean not null default false;

-- triage_sessions_follow_up_columns.sql
alter table public.triage_sessions
  add column if not exists follow_up_7_day_at timestamptz,
  add column if not exists week1_improvement_score integer;

comment on column public.triage_sessions.follow_up_7_day_at is 'Target time for 7-day improvement check-in';
comment on column public.triage_sessions.week1_improvement_score is '1–5 score from POST /checkin';

-- triage_sessions_7day_checkin_sent.sql
alter table public.triage_sessions
  add column if not exists follow_up_sent boolean not null default false;

comment on column public.triage_sessions.follow_up_sent is 'True after 7-day check-in email was sent';

-- triage_sessions_30_day_checkin.sql
alter table public.triage_sessions
  add column if not exists follow_up_30_day_sent boolean not null default false,
  add column if not exists dog_still_home_30_day boolean,
  add column if not exists answered_30_day_at timestamptz;

comment on column public.triage_sessions.dog_still_home_30_day is 'Answer to the 30-day email; dog_still_home is the day 7 answer';

-- triage_sessions_followup_question.sql
alter table public.triage_sessions
  add column if not exists followup_question_asked boolean not null default false,
  add column if not exists followup_question text,
  add column if not exists followup_question_answer text;

-- weekly_checkins.sql
alter table public.triage_sessions
  add column if not exists week2_send_at timestamptz,
  add column if not exists week3_send_at timestamptz,
  add column if not exists week4_send_at timestamptz;

create table if not exists public.weekly_checkins (
  id uuid primary key default gen_random_uuid(),
  session_id text not null,
  week_number integer not null,
  score integer not null,
  tried_first_step text,
  revised_first_step text,
  note text,
  created_at timestamptz not null default now()
);

create index if not exists weekly_checkins_session_week_idx
  on public.weekly_checkins (session_id, week_number, created_at desc);

-- funnel_events.sql
create table if not exists public.funnel_events (
  id bigint generated always as identity primary key,
  session_id text not null,
  event text not null,
  created_at timestamptz not null default now(),
  constraint funnel_events_session_event_key unique (session_id, event),
  constraint funnel_events_event_check check (
    event in ('triage_started', 'triage_completed', 'email_signup', 'return_visit_7d')
  )
);

create index if not exists funnel_events_created_at_idx
  on public.funnel_events (created_at);

-- shelter_inquiries.sql
create table if not exists public.shelter_inquiries (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  name text not null,
  shelter_name text not null,
  email text not null,
  role text
);

comment on table public.shelter_inquiries is 'Demo / partnership requests from shelter portal';

-- shelter_partners.sql
create table if not exists public.shelter_partners (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  slug text not null,
  name text not null,
  contact_email text not null,
  constraint shelter_partners_slug_key unique (slug)
);

create index if not exists shelter_partners_slug_idx on public.shelter_partners (slug);

comment on table public.shelter_partners is 'Shelter partner display name and weekly report recipient; slug matches triage_sessions.referral_source';

-- outreach_targets.sql
create table if not exists public.outreach_targets (
  id uuid primary key default gen_random_uuid(),
  org_name text not null,
  city text not null,
  website text,
  contact_name text not null,
  contact_title text,
  contact_email text,
  specific_detail text not null,
  detail_source_url text not null,
  status text not null default 'drafted',
  drafted_body text,
  sent_at timestamptz,
  replied_at timestamptz,
  created_at timestamptz not null default now(),
  constraint outreach_targets_org_city_key unique (org_name, city),
  constraint outreach_targets_status_check
    check (status in ('drafted', 'approved', 'rejected', 'sent'))
);

create index if not exists outreach_targets_status_idx
  on public.outreach_targets (status, created_at desc);

comment on table public.outreach_targets is
  'Researched shelter contacts and drafted outreach emails; sending is manual';

-- triage_reviews.sql
create table if not exists public.triage_reviews (
  id bigint generated always as identity primary key,
  session_id text not null,
  reviewer text not null,
  severity text,
  verdict text not null,
  note text,
  created_at timestamptz not null default now(),
  constraint triage_reviews_session_reviewer_key unique (session_id, reviewer),
  constraint triage_reviews_verdict_check check (verdict in ('agree', 'disagree'))
);

-- user_interviews.sql
create table if not exists public.user_interviews (
  id uuid primary key default gen_random_uuid(),
  session_id text not null,
  q1 text,
  q2 text,
  q3 text,
  created_at timestamptz not null default now()
);

create index if not exists user_interviews_created_at_idx
  on public.user_interviews (created_at desc);

-- Close every table to the anon key. The backend uses the service role key.
do $$
declare
  t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and not rowsecurity loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end;
$$;

commit;

-- Lets the API see the new columns right away.
notify pgrst, 'reload schema';
