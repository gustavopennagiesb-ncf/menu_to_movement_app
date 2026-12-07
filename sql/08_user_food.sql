-- 08_user_food.sql: foods that readers type in from a nutrition label and choose to share.
--
-- Adds ONE new table. It touches no existing table and no existing row, so the ETL
-- reconciliation (65,219 read = 55,066 loaded + 10,153 rejected) is not affected.
-- Safe to run twice. Run it in the Supabase SQL Editor, as the project owner.
--
-- How it works
--   * The app inserts a row with status = 'pending'. A pending row is never shown to anyone.
--   * The owner reviews the rows and approves the good ones (see the end of this file).
--   * The app lists only status = 'approved' rows, in the "Saved foods" picker.
--   * The app refuses more than 30 new submissions per hour in total, so a public page cannot
--     be used to fill the table (the cap lives in queries.save_user_food).

create table if not exists user_food (
    user_food_id  bigint generated always as identity primary key,
    food_name     text        not null check (char_length(btrim(food_name)) between 1 and 60),
    calories      numeric(7,2) not null check (calories > 0 and calories <= 5000),
    sodium        numeric(8,2)          check (sodium        >= 0 and sodium        <= 20000),
    total_fat     numeric(7,2)          check (total_fat     >= 0 and total_fat     <= 1000),
    dietary_fiber numeric(7,2)          check (dietary_fiber >= 0 and dietary_fiber <= 500),
    protein       numeric(7,2)          check (protein       >= 0 and protein       <= 1000),
    status        text        not null default 'pending'
                  check (status in ('pending', 'approved', 'rejected')),
    submitted_at  timestamptz not null default now(),
    reviewed_at   timestamptz,
    constraint user_food_same_food unique (food_name, calories)
);

-- the same food twice (same name ignoring case, same calories) is one row; the app checks first
create unique index if not exists user_food_same_food_ci on user_food (lower(btrim(food_name)), calories);

-- NULL means "not typed in", never zero. A protein value that is impossible for its calories
-- (protein * 4 > calories) is kept out of totals by calc.tray_nutrients, as for menu items.
comment on column user_food.sodium is 'mg; NULL = left blank';
comment on column user_food.total_fat is 'g; NULL = left blank';

create index if not exists user_food_status_idx on user_food (status, submitted_at);

-- Supabase exposes every table of the public schema through its REST API. Turning row level
-- security on with no policy closes that door for this table: only the database role the
-- app connects with (which bypasses RLS) can read or write it.
alter table user_food enable row level security;

-- ---- Owner's review (run by hand, never by the app) ---------------------------------------
-- See what is waiting:
--   select user_food_id, food_name, calories, sodium, total_fat, dietary_fiber, protein, submitted_at
--   from user_food where status = 'pending' order by submitted_at;
-- Approve one, or reject one:
--   update user_food set status = 'approved', reviewed_at = now() where user_food_id = 1;
--   update user_food set status = 'rejected', reviewed_at = now() where user_food_id = 2;
--
-- ---- Optional hardening (recommended after the course) ------------------------------------
-- The app currently connects with the project's existing database role. A role that can only
-- do what this feature needs would limit the damage if the host were ever compromised:
--   create role m2m_app login password '<set it in the Supabase dashboard, never in a file>';
--   grant select on all tables in schema public to m2m_app;
--   grant insert on user_food to m2m_app;
-- then point DB_USER / DB_PASSWORD in Render at it.
