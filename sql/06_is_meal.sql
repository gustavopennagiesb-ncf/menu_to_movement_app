-- 06_is_meal.sql
-- Tests for the derived is_meal flag on menu_item.
-- The column is created in 04_final_schema.sql and the function refresh_is_meal()
-- is defined and called in 05_etl.sql, so this script only checks the result.
-- Safe to re-run. Run after 04_final_schema.sql and 05_etl.sql.

-- For a database created before is_meal existed (no-op on a current one)
alter table menu_item
  add column if not exists is_meal boolean not null default true;

-- Rule (implemented by refresh_is_meal() in 05_etl.sql): an item is NOT a meal if
--   (a) any yearly name looks like an add-on, substitution or upgrade, or
--   (b) its highest known calorie value is under 30 kcal (water, black coffee, diet soda).
-- Items with no calorie value stay is_meal = true.

-- Test 1: the ETL already recomputed the flag, so both calls must return 0 (idempotent)
select refresh_is_meal() as rows_changed_first_run;
select refresh_is_meal() as rows_changed_second_run;

-- Test 2: final counts (verified on Supabase, run 5 of the ETL: 35,816 meals, 2,021 non-meals, 37,837 total)
select count(*) filter (where is_meal)     as meals,
       count(*) filter (where not is_meal) as non_meals,
       count(*)                            as total_items
from menu_item;

-- Test 3: a sample of what the rule excludes
select i.item_name, max(i.calories) as max_kcal
from menu_item m
join item_year i on i.menu_item_id = m.menu_item_id
where not m.is_meal
group by i.item_name
order by max_kcal desc nulls last
limit 15;
