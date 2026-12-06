-- 07_advanced_queries.sql
-- Advanced SQL and performance: indexes with EXPLAIN (ANALYZE, BUFFERS) before and after,
-- LATERAL joins, a materialized view, and more analysis queries that can feed the app.
--
-- Run after: 04_final_schema.sql, 05_etl.sql, 06_is_meal.sql (needs menu_item.is_meal).
-- Safe to re-run: indexes and the materialized view use "if not exists", and Part 1 drops
-- only the indexes this script creates, so the "before" plans are always taken without them.
-- It does not change any table or any row.
--
-- Formula (same as 03_queries.sql): minutes = kcal / (MET x weight_kg) x 60
-- Meal-view rules (same as the app): year 2018, calories > 0, m.is_meal.
-- Literal values below (McDonald's, 500 kcal, 70 kg) stand in for the app's bound parameters.
--
-- Recorded results and a short reading of each plan: docs/advanced_sql_results.md


-- =====================================================================================
-- PART 1. EXPLAIN BEFORE the indexes
-- =====================================================================================
-- We measure four queries the app runs on every interaction (see queries.py):
--   P1 list_items:          items of one restaurant (filter by restaurant, join to item_year)
--   P2 items_within_budget: the 50 largest meals under a calorie budget (top-N by calories)
--   P3 search_activities:   activity search with ILIKE '%term%'
--   P4 LATERAL top 3:       the 3 highest-calorie meals per restaurant (Part 4, L1)

-- JIT compilation adds tens of milliseconds to some plans on a database this small and hides
-- the effect of the indexes, so it is turned off for this session only (reset at the end).
set jit = off;

drop index if exists idx_menu_item_restaurant;
drop index if exists idx_menu_item_category;
drop index if exists idx_item_year_2018_kcal;
drop index if exists idx_activity_description_trgm;
analyze restaurant; analyze food_category; analyze menu_item; analyze item_year; analyze activity;

-- P1 before
explain (analyze, buffers)
select m.menu_item_id, i.item_name, i.calories
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where r.restaurant_name = 'McDonald''s'
  and i.year = 2018
  and i.calories > 0
  and m.is_meal
order by i.item_name, m.menu_item_id;

-- P2 before
explain (analyze, buffers)
select r.restaurant_name, i.item_name, i.calories
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where i.year = 2018
  and i.calories > 0
  and m.is_meal
  and i.calories <= 500
order by i.calories desc, r.restaurant_name, i.item_name
limit 50;

-- P3 before
explain (analyze, buffers)
select activity_code, activity_description, met_value
from activity
where activity_description ilike '%jog%'
order by (activity_description ilike 'jog%') desc, met_value desc
limit 20;

-- P4 before
explain (analyze, buffers)
select r.restaurant_name, top.item_name, top.calories
from restaurant r
cross join lateral (
  select i.item_name, i.calories
  from menu_item m
  join item_year i on i.menu_item_id = m.menu_item_id and i.year = 2018
  where m.restaurant_id = r.restaurant_id
    and m.is_meal
    and i.calories > 0
  order by i.calories desc, i.item_name
  limit 3
) top
order by r.restaurant_name, top.calories desc;


-- =====================================================================================
-- PART 2. INDEXES
-- =====================================================================================
-- Primary keys already index restaurant_name (unique), item_year (menu_item_id, year)
-- and activity_code. PostgreSQL does NOT index foreign keys automatically, so a filter
-- or join "by restaurant" has to scan all 37,837 menu items.

-- Every per-restaurant query (list_items, LATERAL top-N, chain comparisons) filters by restaurant.
create index if not exists idx_menu_item_restaurant on menu_item (restaurant_id);

-- Category filters (Entrees, Burgers, ...) and the foreign key to food_category.
create index if not exists idx_menu_item_category on menu_item (food_category_id);

-- Partial index that matches the meal-view rule: only 2018 rows with calories.
-- Sorted by calories, so "largest meals under a budget ... limit 50" can read the index
-- from the budget downward and stop after 50 rows instead of sorting everything.
create index if not exists idx_item_year_2018_kcal
  on item_year (calories desc, menu_item_id)
  where year = 2018 and calories > 0;

-- Trigram index so ILIKE '%term%' (leading wildcard) can use an index at all.
-- On Supabase pg_trgm is available; it may also be enabled from Database > Extensions.
create extension if not exists pg_trgm;
create index if not exists idx_activity_description_trgm
  on activity using gin (activity_description gin_trgm_ops);

analyze menu_item; analyze item_year; analyze activity;


-- =====================================================================================
-- PART 3. EXPLAIN AFTER the indexes (same four queries)
-- =====================================================================================

-- P1 after
explain (analyze, buffers)
select m.menu_item_id, i.item_name, i.calories
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where r.restaurant_name = 'McDonald''s'
  and i.year = 2018
  and i.calories > 0
  and m.is_meal
order by i.item_name, m.menu_item_id;

-- P2 after
explain (analyze, buffers)
select r.restaurant_name, i.item_name, i.calories
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where i.year = 2018
  and i.calories > 0
  and m.is_meal
  and i.calories <= 500
order by i.calories desc, r.restaurant_name, i.item_name
limit 50;

-- P3 after. activity has only 1,111 rows, so a sequential scan is already cheap; the planner
-- picks the trigram index only when it estimates few matches (it does for 'jog').
explain (analyze, buffers)
select activity_code, activity_description, met_value
from activity
where activity_description ilike '%jog%'
order by (activity_description ilike 'jog%') desc, met_value desc
limit 20;

-- P4 after. Warning: here the new partial index can make the plan WORSE. The planner assumes
-- the 96 restaurants are spread evenly over the calorie index, so it expects to find 3 rows of
-- a given restaurant after a few dozen index entries; in reality it reads about 2,500 per
-- restaurant. The fix is not another index on the base tables (restaurant and calories are in
-- different tables) but the materialized view in Part 4 and the rewritten L1 in Part 5.
explain (analyze, buffers)
select r.restaurant_name, top.item_name, top.calories
from restaurant r
cross join lateral (
  select i.item_name, i.calories
  from menu_item m
  join item_year i on i.menu_item_id = m.menu_item_id and i.year = 2018
  where m.restaurant_id = r.restaurant_id
    and m.is_meal
    and i.calories > 0
  order by i.calories desc, i.item_name
  limit 3
) top
order by r.restaurant_name, top.calories desc;


-- =====================================================================================
-- PART 4. MATERIALIZED VIEW: minutes per meal and activity
-- =====================================================================================
-- One row per 2018 meal (calories > 0, is_meal) and per default activity of the app
-- (competitive soccer, casual soccer, jogging, walking). Joining every item with all 1,111
-- activities would give about 24 million rows, too much for the Supabase free plan, so the
-- view keeps the four activities the app shows by default; other activities are computed live.
-- Minutes are stored for a 70 kg reference person; for any weight w:
--     minutes(w) = minutes_70kg * 70 / w      (the formula is linear in 1 / weight)
-- Refresh after each ETL run. Run this one statement **on its own**, not inside this script
-- and not inside 05_etl.sql:
--     refresh materialized view concurrently mv_meal_minutes;
-- PostgreSQL rejects the CONCURRENTLY form inside a transaction, a function or a
-- multi-command string, and both the Supabase SQL Editor (one implicit transaction per
-- submission) and the `do $etl$ ... $etl$` block in 05_etl.sql are exactly that. The plain
-- form further down this script is transaction-safe and is what this script uses.
--
-- Dropped and recreated rather than `if not exists`, so that editing the definition above and
-- re-running this script actually changes the view. With `if not exists` the create is skipped
-- and the refresh re-runs the OLD definition, which would answer by an outdated meal rule while
-- every base-table query answers by the current one, and nothing would report an error.
-- The two indexes below are recreated with it.
drop materialized view if exists mv_meal_minutes;
create materialized view mv_meal_minutes as
select m.menu_item_id,
       r.restaurant_name,
       c.category_name,
       i.item_name,
       i.calories,
       a.activity_code,
       a.activity_description,
       a.met_value,
       round(i.calories / (a.met_value * 70) * 60, 1) as minutes_70kg
from item_year i
join menu_item m     on m.menu_item_id = i.menu_item_id
join restaurant r    on r.restaurant_id = m.restaurant_id
join food_category c on c.food_category_id = m.food_category_id
join activity a      on a.activity_code in ('15605', '15610', '12020', '17160')
where i.year = 2018
  and i.calories > 0
  and m.is_meal;

-- The unique index is required for REFRESH ... CONCURRENTLY (the app can keep reading during a refresh).
create unique index if not exists idx_mv_meal_minutes_key
  on mv_meal_minutes (menu_item_id, activity_code);
-- Restaurant and calories now live in the same row, so one composite index can serve
-- "top N meals of a restaurant" directly (see L1 in Part 5). On the base tables this is not
-- possible because restaurant is in menu_item and calories in item_year.
create index if not exists idx_mv_meal_minutes_top
  on mv_meal_minutes (activity_code, restaurant_name, calories desc);

-- Plain refresh, not CONCURRENTLY: see the note above the view. This form takes an
-- ACCESS EXCLUSIVE lock (readers wait) but runs inside a transaction, so the whole script
-- can be submitted at once in the Supabase SQL Editor.
refresh materialized view mv_meal_minutes;
analyze mv_meal_minutes;

-- Check 1: rows = 2018 meals with calories x 4 activities
select (select count(*) from mv_meal_minutes) as view_rows,
       (select count(*)
          from item_year i join menu_item m on m.menu_item_id = i.menu_item_id
         where i.year = 2018 and i.calories > 0 and m.is_meal) * 4 as expected_rows;

-- Check 2: the Big Mac reproduces the verified numbers (49, 62, 66, 132 minutes at 70 kg)
select activity_description, met_value, round(minutes_70kg) as minutes
from mv_meal_minutes
where restaurant_name = 'McDonald''s' and item_name = 'Big Mac'
order by minutes;

-- MV1. Same answer for another weight (here 90 kg) without recomputing from the base tables
select activity_description, round(minutes_70kg * 70 / 90.0) as minutes_90kg
from mv_meal_minutes
where restaurant_name = 'McDonald''s' and item_name = 'Big Mac'
order by minutes_90kg;

-- MV2. Median walking minutes for a main dish, per chain (at least 20 mains), from the view
select restaurant_name,
       count(*) as mains,
       round(percentile_cont(0.5) within group (order by minutes_70kg)::numeric) as median_walking_minutes_70kg
from mv_meal_minutes
where activity_code = '17160'
  and category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
group by restaurant_name
having count(*) >= 20
order by median_walking_minutes_70kg desc
limit 10;

-- Speed check: the same per-chain question from the view vs from the base tables
explain (analyze, buffers)
select restaurant_name, avg(minutes_70kg)
from mv_meal_minutes
where activity_code = '17160'
group by restaurant_name;

explain (analyze, buffers)
select r.restaurant_name, avg(round(i.calories / (a.met_value * 70) * 60, 1))
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
join activity a   on a.activity_code = '17160'
where i.year = 2018 and i.calories > 0 and m.is_meal
group by r.restaurant_name;


-- =====================================================================================
-- PART 5. LATERAL QUERIES
-- =====================================================================================

-- L1. The 3 highest-calorie meals of each restaurant in 2018, with the minutes of walking
--     for pleasure (Compendium 17160, 3.5 MET) at 70 kg.
--     LATERAL runs the inner "order by ... limit 3" once per restaurant: a top-N per group,
--     which a plain join cannot express. This is P4 from Part 1, rewritten to read the
--     materialized view: with idx_mv_meal_minutes_top each restaurant costs one short index
--     scan that stops after 3 rows (compare its EXPLAIN below with P4 before and after).
select r.restaurant_name,
       top.position,
       top.item_name,
       top.calories,
       round(top.minutes_70kg) as walking_minutes_70kg
from restaurant r
cross join lateral (
  select v.item_name,
         v.calories,
         v.minutes_70kg,
         row_number() over (order by v.calories desc, v.item_name) as position
  from mv_meal_minutes v
  where v.restaurant_name = r.restaurant_name
    and v.activity_code = '17160'
  order by v.calories desc, v.item_name
  limit 3
) top
order by r.restaurant_name, top.position;

explain (analyze, buffers)
select r.restaurant_name, top.item_name, top.calories
from restaurant r
cross join lateral (
  select v.item_name, v.calories
  from mv_meal_minutes v
  where v.restaurant_name = r.restaurant_name
    and v.activity_code = '17160'
  order by v.calories desc, v.item_name
  limit 3
) top
order by r.restaurant_name, top.calories desc;

-- L2. For each default activity, the 5 McDonald's 2018 meals that take the longest to burn
--     at 70 kg. The outer row (the activity) is passed into the subquery, so the minutes are
--     computed with that activity's MET and ranked inside it.
--     The four activities are picked in a CTE instead of a WHERE on the outer table. A
--     CROSS JOIN LATERAL is evaluated before the outer WHERE, so `from activity a ... where
--     a.activity_code in (...)` would run the McDonald's top-5 scan 1,111 times and throw
--     1,107 of the results away. Same answer, 4 executions instead of 1,111.
with act as (
  select activity_code, activity_description, met_value
  from activity
  where activity_code in ('15605', '15610', '12020', '17160')
)
select a.activity_description,
       a.met_value,
       worst.item_name,
       worst.calories,
       worst.minutes_70kg
from act a
cross join lateral (
  select i.item_name,
         i.calories,
         round(i.calories / (a.met_value * 70) * 60) as minutes_70kg
  from menu_item m
  join restaurant r on r.restaurant_id = m.restaurant_id
  join item_year i  on i.menu_item_id = m.menu_item_id and i.year = 2018
  where r.restaurant_name = 'McDonald''s'
    and m.is_meal
    and i.calories > 0
  order by i.calories desc, i.item_name
  limit 5
) worst
order by a.met_value desc, worst.minutes_70kg desc;

-- L3. "What can I eat for one hour of jogging?" For each restaurant, the main dish whose calories
--     are closest to what 60 minutes of jogging burns at 70 kg (7.5 MET x 70 kg x 1 h = 525 kcal).
--     The budget is computed once from the activity table and passed into the LATERAL subquery.
--     LEFT JOIN LATERAL keeps restaurants that have no main dish (shown with NULLs).
with budget as (
  select a.activity_description, a.met_value * 70 as kcal_per_hour_70kg    -- kcal = MET x kg x hours
  from activity a
  where a.activity_code = '12020'                       -- jogging, general
)
select r.restaurant_name,
       round(b.kcal_per_hour_70kg) as budget_kcal,
       pick.category_name,
       pick.item_name,
       pick.calories,
       round(pick.calories / b.kcal_per_hour_70kg * 60) as jogging_minutes_70kg
from restaurant r
cross join budget b
left join lateral (
  select c.category_name, i.item_name, i.calories
  from menu_item m
  join food_category c on c.food_category_id = m.food_category_id
  join item_year i     on i.menu_item_id = m.menu_item_id and i.year = 2018
  where m.restaurant_id = r.restaurant_id
    and m.is_meal
    and i.calories > 0
    and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
  order by abs(i.calories - b.kcal_per_hour_70kg), i.calories, i.item_name
  limit 1
) pick on true
order by pick.item_name is null, r.restaurant_name;


-- =====================================================================================
-- PART 6. MORE ANALYSIS QUERIES (each can back a chart or table in the app)
-- =====================================================================================

-- A1. Share of "heavy" mains (over 1,000 kcal, about 2 hours of walking at 70 kg) per chain.
--     FILTER computes several conditional counts in one pass.
select r.restaurant_name,
       count(*)                                        as mains,
       count(*) filter (where i.calories > 1000)       as over_1000_kcal,
       round(100.0 * count(*) filter (where i.calories > 1000) / count(*), 1) as pct_over_1000_kcal
from item_year i
join menu_item m     on m.menu_item_id = i.menu_item_id
join restaurant r    on r.restaurant_id = m.restaurant_id
join food_category c on c.food_category_id = m.food_category_id
where i.year = 2018 and i.calories > 0 and m.is_meal
  and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
group by r.restaurant_name
having count(*) >= 20
order by pct_over_1000_kcal desc, r.restaurant_name
limit 10;

-- A2. Calorie distribution of 2018 meals in 250 kcal bands (histogram for the app),
--     with the cumulative share using a window over the grouped result.
with banded as (
  select least(width_bucket(i.calories, 0, 2000, 8), 9) as band
  from item_year i
  join menu_item m on m.menu_item_id = i.menu_item_id
  where i.year = 2018 and i.calories > 0 and m.is_meal
)
select case when band = 9 then '2000+'
            else ((band - 1) * 250)::text || '-' || (band * 250 - 1)::text end as kcal_band,
       count(*) as meals,
       round(100.0 * count(*) / sum(count(*)) over (), 1)                    as pct_meals,
       round(100.0 * sum(count(*)) over (order by band) / sum(count(*)) over (), 1) as cumulative_pct
from banded
group by band
order by band;

-- A3. Category totals per chain and overall, with GROUPING SETS (one query, three levels).
--     grouping() tells which rows are subtotals.
select case when grouping(r.restaurant_name) = 1 then '(all chains)' else r.restaurant_name end as restaurant_name,
       case when grouping(c.category_name)   = 1 then '(all categories)' else c.category_name end as category_name,
       count(*)                        as meals,
       round(avg(i.calories))          as avg_kcal
from item_year i
join menu_item m     on m.menu_item_id = i.menu_item_id
join restaurant r    on r.restaurant_id = m.restaurant_id
join food_category c on c.food_category_id = m.food_category_id
where i.year = 2018 and i.calories > 0 and m.is_meal
  and r.restaurant_name in ('McDonald''s', 'Burger King', 'Wendy''s')
group by grouping sets ((r.restaurant_name, c.category_name), (r.restaurant_name), ())
order by grouping(r.restaurant_name), r.restaurant_name, grouping(c.category_name), avg_kcal desc;

-- A4. Data quality check with LAG: the same menu_item_id with very different calories in 2017
--     and 2018. Most large jumps look like entry errors or a changed serving (for example a whole
--     cake vs a slice), so this list is for review, not for the app's main views.
--     Starbucks is excluded (its 2017 and 2018 menus are not comparable).
with history as (
  select r.restaurant_name,
         i.menu_item_id,
         i.year,
         i.item_name,
         i.calories,
         lag(i.calories) over (partition by i.menu_item_id order by i.year) as calories_prev_year
  from item_year i
  join menu_item m  on m.menu_item_id = i.menu_item_id
  join restaurant r on r.restaurant_id = m.restaurant_id
  where m.is_meal and i.calories > 0 and r.restaurant_name <> 'Starbucks'
)
select restaurant_name, item_name, calories_prev_year as kcal_2017, calories as kcal_2018,
       calories - calories_prev_year as change_kcal
from history
where year = 2018 and calories_prev_year is not null and calories <> calories_prev_year
order by abs(calories - calories_prev_year) desc, restaurant_name, item_name
limit 15;

-- A5. Chain ranking by median main-dish calories: rank, quartile (NTILE) and percent rank,
--     so the app can say "this chain is in the top quarter".
with medians as (
  select r.restaurant_name,
         percentile_cont(0.5) within group (order by i.calories) as median_kcal
  from item_year i
  join menu_item m     on m.menu_item_id = i.menu_item_id
  join restaurant r    on r.restaurant_id = m.restaurant_id
  join food_category c on c.food_category_id = m.food_category_id
  where i.year = 2018 and i.calories > 0 and m.is_meal
    and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
  group by r.restaurant_name
  having count(*) >= 20
)
select restaurant_name,
       round(median_kcal::numeric)                                   as median_kcal,
       rank()         over (order by median_kcal desc)               as kcal_rank,
       ntile(4)       over (order by median_kcal desc)               as quartile,
       round((percent_rank() over (order by median_kcal))::numeric, 2) as percent_rank
from medians
order by kcal_rank, restaurant_name;

-- A6. Kids' meals vs other meals per chain (2018): how many kids' items each chain lists and
--     how their average calories compare with the rest of the menu. No minutes are shown here:
--     the Compendium MET values are for adults (19-59), so they do not apply to children.
select r.restaurant_name,
       count(*) filter (where i.kids_meal)                                       as kids_items,
       round(avg(i.calories) filter (where i.kids_meal))                         as kids_avg_kcal,
       round(avg(i.calories) filter (where i.kids_meal is not true))             as other_avg_kcal,
       round(100.0 * avg(i.calories) filter (where i.kids_meal)
                   / avg(i.calories) filter (where i.kids_meal is not true))     as kids_pct_of_other
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where i.year = 2018 and i.calories > 0 and m.is_meal
group by r.restaurant_name
having count(*) filter (where i.kids_meal) >= 5
order by kids_pct_of_other desc, r.restaurant_name;

-- A7. How long the same 500 kcal take in each Compendium major heading: shortest, median and
--     longest activity time at 70 kg (shows the spread of effort between activity types).
select major_heading,
       count(*)                                                                            as activities,
       round(500 / (max(met_value) * 70) * 60)                                             as fastest_minutes,
       round((500 / (percentile_cont(0.5) within group (order by met_value) * 70) * 60)::numeric) as median_minutes,
       round(500 / (min(met_value) * 70) * 60)                                             as slowest_minutes
from activity
group by major_heading
having count(*) >= 10
order by median_minutes, major_heading;

-- A8. Best protein per walking minute among mains (protein * 4 <= calories keeps only
--     physically possible values, as in 03_queries.sql Q3). DISTINCT ON keeps the best item per chain.
select distinct on (r.restaurant_name)
       r.restaurant_name,
       i.item_name,
       i.calories,
       i.protein,
       round(i.protein / (i.calories / (a.met_value * 70) * 60), 2) as protein_g_per_walking_minute
from item_year i
join menu_item m     on m.menu_item_id = i.menu_item_id
join restaurant r    on r.restaurant_id = m.restaurant_id
join food_category c on c.food_category_id = m.food_category_id
join activity a      on a.activity_code = '17160'       -- walking for pleasure, 3.5 MET
where i.year = 2018 and i.calories >= 300 and m.is_meal
  and i.protein is not null and i.protein * 4 <= i.calories
  and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza', 'Salads')
order by r.restaurant_name, protein_g_per_walking_minute desc, i.item_name;

reset jit;
