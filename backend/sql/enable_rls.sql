-- Closes every table in the public schema to the anon key. Run in the Supabase SQL
-- editor. With row level security on and no policy, only the service role key can read
-- or write, so SUPABASE_KEY on the backend must be the service role key. If it is the
-- anon key, every query returns zero rows. Safe to run again after adding a table.

do $$
declare
  t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and not rowsecurity loop
    execute format('alter table public.%I enable row level security', t.tablename);
  end loop;
end;
$$;
