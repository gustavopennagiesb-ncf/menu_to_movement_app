-- Milestone 2, part 3: the five queries that turn the loaded data into information.
-- Run after 04_final_schema.sql, 05_etl.sql and 06_is_meal.sql.

-- Q1. How many minutes of each activity does it take to burn a Big Mac (McDonald's, 2018) at 70 kg?
select a.activity_description,
       a.met_value,
       round(i.calories / (a.met_value * 70) * 60) as minutes
from item_year i
join menu_item m  on m.menu_item_id = i.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
cross join activity a
where r.restaurant_name = 'McDonald''s'
  and i.item_name = 'Big Mac'
  and i.year = 2018
  and a.activity_code in ('15605', '15610', '12020', '17160')   -- competitive soccer, casual soccer, jogging, walking
order by minutes;

-- Q2. Restaurants with the highest median calories for main dishes (no toppings or sides)
select r.restaurant_name,
       count(*) as items,
       round(percentile_cont(0.5) within group (order by i.calories)::numeric) as median_kcal
from item_year i
join menu_item m      on m.menu_item_id = i.menu_item_id
join restaurant r     on r.restaurant_id = m.restaurant_id
join food_category c  on c.food_category_id = m.food_category_id
where i.year = 2018
  and i.calories > 0
  and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
group by r.restaurant_name
having count(*) >= 20
order by median_kcal desc
limit 10;

-- Q3. Window function: the 3 items with the most protein per 100 kcal in each category
with base as (
  select c.category_name, r.restaurant_name, i.item_name,
         i.calories, i.protein,
         round(i.protein / i.calories * 100, 1) as protein_per_100kcal
  from item_year i
  join menu_item m     on m.menu_item_id = i.menu_item_id
  join restaurant r    on r.restaurant_id = m.restaurant_id
  join food_category c on c.food_category_id = m.food_category_id
  where i.year = 2018 and i.calories >= 100 and i.protein is not null
    and i.protein * 4 <= i.calories          -- discards data entry errors (physically impossible protein)
    and c.category_name <> 'Toppings & Ingredients'
),
ranked as (
  select *, row_number() over (partition by category_name order by protein_per_100kcal desc, calories desc, item_name) as position
  from base
)
select category_name, position, restaurant_name, item_name, calories, protein, protein_per_100kcal
from ranked
where position <= 3
order by category_name, position, item_name;

-- Q4. How many items have calories, by year (data quality)
select year,
       count(*) as items,
       count(calories) as with_calories,
       round(100.0 * count(calories) / count(*), 1) as pct_with_calories,
       count(*) filter (where calories = 0) as zero_calories
from item_year
group by year
order by year;

-- Q5. Items renamed between 2017 and 2018 (shows why item_year is separate from menu_item)
select r.restaurant_name, a.item_name as name_2017, b.item_name as name_2018, b.calories as kcal_2018
from item_year a
join item_year b on b.menu_item_id = a.menu_item_id and b.year = 2018
join menu_item m on m.menu_item_id = a.menu_item_id
join restaurant r on r.restaurant_id = m.restaurant_id
where a.year = 2017 and a.item_name <> b.item_name and b.calories is not null
order by r.restaurant_name, a.item_name
limit 10;
