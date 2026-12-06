-- Milestone 2, part 1: final tables (3NF) + ETL control tables
-- Prerequisite: stg_menustat and stg_compendium already imported from CSV into Supabase.
-- Safe to run again (create ... if not exists).

create table if not exists restaurant (
  restaurant_id   integer generated always as identity primary key,
  restaurant_name text not null unique
);

create table if not exists food_category (
  food_category_id integer generated always as identity primary key,
  category_name    text not null unique
);

-- Attributes that do NOT change between years (checked in the data: no item changes restaurant or category)
-- is_meal is derived, not a source column: 05_etl.sql recomputes it on every run with refresh_is_meal().
-- The default true keeps the insert in 05_etl.sql working before the flag is computed.
create table if not exists menu_item (
  menu_item_id     integer primary key,
  restaurant_id    integer not null references restaurant (restaurant_id),
  food_category_id integer not null references food_category (food_category_id),
  is_meal          boolean not null default true
);

-- For a database created before is_meal existed
alter table menu_item
  add column if not exists is_meal boolean not null default true;

-- Attributes that change by year (name and description change for thousands of items)
create table if not exists item_year (
  menu_item_id      integer  not null references menu_item (menu_item_id),
  year              smallint not null check (year between 2000 and 2100),
  item_name         text     not null,
  item_description  text,
  serving_size      numeric  check (serving_size > 0),
  serving_size_unit text,
  calories          numeric  check (calories >= 0),   -- can be NULL: about 17% of rows have no calorie value
  total_fat         numeric  check (total_fat >= 0),
  saturated_fat     numeric  check (saturated_fat >= 0),
  trans_fat         numeric  check (trans_fat >= 0),
  cholesterol       numeric  check (cholesterol >= 0),
  sodium            numeric  check (sodium >= 0),
  potassium         numeric  check (potassium >= 0),
  carbohydrates     numeric  check (carbohydrates >= 0),
  protein           numeric  check (protein >= 0),
  sugar             numeric  check (sugar >= 0),
  dietary_fiber     numeric  check (dietary_fiber >= 0),
  calories_100g     numeric  check (calories_100g >= 0),
  protein_100g      numeric  check (protein_100g >= 0),
  kids_meal          boolean,
  limited_time_offer boolean,
  regional           boolean,
  shareable          boolean,
  primary key (menu_item_id, year)
);

create table if not exists activity (
  activity_code        text primary key check (activity_code ~ '^[0-9]{5}$'),
  major_heading        text    not null,
  met_value            numeric not null check (met_value > 0 and met_value < 30),
  activity_description text    not null
);

-- ===== ETL control tables =====
-- discarded rows, each with a reason (rebuilt on every run, so it does not accumulate)
create table if not exists etl_rejects (
  source_table text not null,
  source_key   text not null,
  reason       text not null,
  detail       text,
  primary key (source_table, source_key)
);

-- one row per step and per run (history of all runs)
create table if not exists etl_step_counts (
  run_id        integer     not null,
  step          text        not null,
  rows_in       integer     not null,
  rows_inserted integer     not null default 0,
  rows_updated  integer     not null default 0,
  rows_unchanged integer    not null default 0,
  rows_rejected integer     not null default 0,
  run_at        timestamptz not null default now(),
  primary key (run_id, step)
);
