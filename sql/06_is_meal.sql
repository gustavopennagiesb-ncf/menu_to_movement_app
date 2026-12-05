-- 06_is_meal.sql
-- Adds a year-invariant is_meal flag to menu_item and a function that recomputes it.
-- Safe to re-run. Run after 04_final_schema.sql and 05_etl.sql.

-- The default keeps the existing ETL insert into menu_item working unchanged
alter table menu_item
  add column if not exists is_meal boolean not null default true;

-- Rule: an item is NOT a meal if
--   (a) any yearly name looks like an add-on, substitution or upgrade, or
--   (b) its highest known calorie value is under 30 kcal (water, black coffee, diet soda).
-- Items with no calorie value stay is_meal = true.
-- Returns how many rows changed, so a second run must return 0.
create or replace function refresh_is_meal() returns integer
language plpgsql as $$
declare
  v_changed integer;
begin
  with calc as (
    select m.menu_item_id,
           not (
             coalesce(bool_or(i.item_name ~* 'add[- ]?ons?\y|^add\y|substitut|upgrade'), false)
             or coalesce(max(i.calories) < 30, false)
           ) as should_be_meal
    from menu_item m
    left join item_year i on i.menu_item_id = m.menu_item_id
    group by m.menu_item_id
  ),
  upd as (
    update menu_item m
    set is_meal = c.should_be_meal
    from calc c
    where c.menu_item_id = m.menu_item_id
      and m.is_meal is distinct from c.should_be_meal
    returning 1
  )
  select count(*) into v_changed from upd;
  return v_changed;
end
$$;

-- Test 1: first run changes rows, second run must return 0 (idempotent)
select refresh_is_meal() as rows_changed_first_run;
select refresh_is_meal() as rows_changed_second_run;

-- Test 2: final counts (verified on Supabase: 35,824 meals, 2,013 non-meals, 37,837 total)
select count(*) filter (where is_meal)     as meals,
       count(*) filter (where not is_meal) as non_meals,
       count(*)                            as total_items
from menu_item;
