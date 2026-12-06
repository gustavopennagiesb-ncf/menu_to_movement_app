-- Milestone 2, part 2: ETL (cleans, validates, rejects with a reason, and loads without duplicates)

-- text -> number: removes commas and spaces; returns NULL if the text is not a number
create or replace function etl_num(t text) returns numeric
language sql immutable as $$
  select case
    when replace(trim(t), ',', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
    then replace(trim(t), ',', '')::numeric
  end
$$;

-- Derived flag: an item is NOT a meal if
--   (a) any yearly name looks like an add-on, substitution or upgrade, or
--   (b) its highest known calorie value is under 30 kcal (water, black coffee, diet soda).
-- Items with no calorie value stay is_meal = true.
-- Returns how many rows changed, so a second run must return 0.
-- Defined here, before the DO block below calls it. 06_is_meal.sql runs the tests for it.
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

-- each stg_menustat row with its reject reason (NULL = valid row)
create or replace view etl_stage_menustat as
select s.*,
  case
    when s."Menu_Item_ID" is null or s."Year" is null
      or nullif(trim(s."Item_Name"), '') is null
      or nullif(trim(s.restaurant), '') is null
      or nullif(trim(s."Food_Category"), '') is null            then 'BAD_KEY'
    when trim(s."Food_Category") = 'Toppings & Ingredients'     then 'NON_MEAL_TOPPING'
    when row_number() over (partition by s."Menu_Item_ID", s."Year"
                            order by s."Item_Name") > 1         then 'DUPLICATE_KEY'
  end as reject_reason
from stg_menustat s;

do $etl$
declare
  v_run int;
  v_in int; v_rej int; v_ins int; v_upd int; v_same int;
begin
  select coalesce(max(run_id), 0) + 1 into v_run from etl_step_counts;

  -- ---------- rejects (rebuilt from scratch on every run) ----------
  delete from etl_rejects;

  insert into etl_rejects (source_table, source_key, reason, detail)
  select 'stg_menustat', "Menu_Item_ID" || '-' || "Year", reject_reason,
         left(trim(restaurant) || ' | ' || trim("Item_Name"), 200)
  from etl_stage_menustat where reject_reason is not null;

  insert into etl_rejects (source_table, source_key, reason, detail)
  select 'stg_compendium', coalesce(activity_code, '(null)') || '#' || row_number() over (),
         case when trim(activity_code) !~ '^[0-9]{5}$' or activity_code is null then 'BAD_CODE'
              else 'MET_OUT_OF_RANGE' end,
         left(activity_description, 200)
  from stg_compendium
  where activity_code is null or trim(activity_code) !~ '^[0-9]{5}$'
     or met_value is null or met_value <= 0 or met_value >= 30
     or nullif(trim(activity_description), '') is null or nullif(trim(major_heading), '') is null;

  -- ---------- restaurant ----------
  select count(distinct trim(restaurant)) into v_in from etl_stage_menustat where reject_reason is null;
  with up as (
    insert into restaurant (restaurant_name)
    select distinct trim(restaurant) from etl_stage_menustat where reject_reason is null
    on conflict (restaurant_name) do nothing
    returning 1)
  select count(*) into v_ins from up;
  insert into etl_step_counts values (v_run, 'restaurant', v_in, v_ins, 0, v_in - v_ins, 0);

  -- ---------- food_category ----------
  select count(distinct trim("Food_Category")) into v_in from etl_stage_menustat where reject_reason is null;
  with up as (
    insert into food_category (category_name)
    select distinct trim("Food_Category") from etl_stage_menustat where reject_reason is null
    on conflict (category_name) do nothing
    returning 1)
  select count(*) into v_ins from up;
  insert into etl_step_counts values (v_run, 'food_category', v_in, v_ins, 0, v_in - v_ins, 0);

  -- ---------- menu_item (one per item; the most recent year wins) ----------
  select count(distinct "Menu_Item_ID") into v_in from etl_stage_menustat where reject_reason is null;
  with src as (
    select distinct on (s."Menu_Item_ID") s."Menu_Item_ID"::int as menu_item_id,
           r.restaurant_id, c.food_category_id
    from etl_stage_menustat s
    join restaurant r    on r.restaurant_name = trim(s.restaurant)
    join food_category c on c.category_name   = trim(s."Food_Category")
    where s.reject_reason is null
    order by s."Menu_Item_ID", s."Year" desc),
  up as (
    insert into menu_item (menu_item_id, restaurant_id, food_category_id)
    select * from src
    on conflict (menu_item_id) do update
      set restaurant_id = excluded.restaurant_id, food_category_id = excluded.food_category_id
      where (menu_item.restaurant_id, menu_item.food_category_id)
            is distinct from (excluded.restaurant_id, excluded.food_category_id)
    returning (xmax = 0) as inserted)
  select count(*) filter (where inserted), count(*) filter (where not inserted) into v_ins, v_upd from up;
  insert into etl_step_counts values (v_run, 'menu_item', v_in, v_ins, v_upd, v_in - v_ins - v_upd, 0);

  -- ---------- item_year ----------
  select count(*) into v_in from etl_stage_menustat where reject_reason is null;
  select count(*) into v_rej from etl_stage_menustat where reject_reason is not null;
  with up as (
    insert into item_year
    select s."Menu_Item_ID"::int, s."Year"::smallint, trim(s."Item_Name"),
           nullif(trim(s."Item_Description"), ''),
           nullif(etl_num(s."Serving_Size"), 0), nullif(trim(s."Serving_Size_Unit"), ''),
           etl_num(s."Calories"), etl_num(s."Total_Fat"), etl_num(s."Saturated_Fat"), etl_num(s."Trans_Fat"),
           etl_num(s."Cholesterol"), etl_num(s."Sodium"), etl_num(s."Potassium"), etl_num(s."Carbohydrates"),
           etl_num(s."Protein"), etl_num(s."Sugar"), etl_num(s."Dietary_Fiber"),
           etl_num(s."Calories_100g"), etl_num(s."Protein_100g"),
           s."Kids_Meal" = 1, s."Limited_Time_Offer" = 1, s."Regional" = 1, s."Shareable" = 1
    from etl_stage_menustat s
    where s.reject_reason is null
    on conflict (menu_item_id, year) do update set
      item_name = excluded.item_name, item_description = excluded.item_description,
      serving_size = excluded.serving_size, serving_size_unit = excluded.serving_size_unit,
      calories = excluded.calories, total_fat = excluded.total_fat, saturated_fat = excluded.saturated_fat,
      trans_fat = excluded.trans_fat, cholesterol = excluded.cholesterol, sodium = excluded.sodium,
      potassium = excluded.potassium, carbohydrates = excluded.carbohydrates, protein = excluded.protein,
      sugar = excluded.sugar, dietary_fiber = excluded.dietary_fiber,
      calories_100g = excluded.calories_100g, protein_100g = excluded.protein_100g,
      kids_meal = excluded.kids_meal, limited_time_offer = excluded.limited_time_offer,
      regional = excluded.regional, shareable = excluded.shareable
    where item_year is distinct from excluded
    returning (xmax = 0) as inserted)
  select count(*) filter (where inserted), count(*) filter (where not inserted) into v_ins, v_upd from up;
  insert into etl_step_counts values (v_run, 'item_year', v_in, v_ins, v_upd, v_in - v_ins - v_upd, v_rej);

  -- check: rows read = rows loaded + rows rejected (otherwise everything is rolled back)
  select count(*) into v_in from stg_menustat;
  select count(*) into v_ins from item_year;
  select count(*) into v_rej from etl_rejects where source_table = 'stg_menustat';
  if v_in <> v_ins + v_rej then
    raise exception 'ETL does not reconcile: read % <> loaded % + rejected %', v_in, v_ins, v_rej;
  end if;

  -- ---------- activity ----------
  select count(*) into v_in from stg_compendium;
  select count(*) into v_rej from etl_rejects where source_table = 'stg_compendium';
  with up as (
    insert into activity
    select trim(activity_code), trim(major_heading), met_value::numeric, trim(activity_description)
    from stg_compendium
    where activity_code is not null and trim(activity_code) ~ '^[0-9]{5}$'
      and met_value > 0 and met_value < 30
      and nullif(trim(activity_description), '') is not null and nullif(trim(major_heading), '') is not null
    on conflict (activity_code) do update
      set major_heading = excluded.major_heading, met_value = excluded.met_value,
          activity_description = excluded.activity_description
      where activity is distinct from excluded
    returning (xmax = 0) as inserted)
  select count(*) filter (where inserted), count(*) filter (where not inserted) into v_ins, v_upd from up;
  insert into etl_step_counts values (v_run, 'activity', v_in, v_ins, v_upd, v_in - v_rej - v_ins - v_upd, v_rej);

  -- ---------- is_meal (derived flag, recomputed on every run) ----------
  select count(*) into v_in from menu_item;
  v_upd := refresh_is_meal();
  insert into etl_step_counts values (v_run, 'is_meal', v_in, 0, v_upd, v_in - v_upd, 0);
end
$etl$;

-- Result of this run (the latest)
select step, rows_in, rows_inserted, rows_updated, rows_unchanged, rows_rejected
from etl_step_counts
where run_id = (select max(run_id) from etl_step_counts)
order by case step when 'restaurant' then 1 when 'food_category' then 2 when 'menu_item' then 3
                   when 'item_year' then 4 when 'activity' then 5 else 6 end;
