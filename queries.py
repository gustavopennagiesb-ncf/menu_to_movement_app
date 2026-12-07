"""All SQL for the app. Every function takes the Streamlit SQL connection
and returns a pandas DataFrame. User text is always passed as a bound parameter."""

from __future__ import annotations

import pandas as pd

YEAR = 2018
TTL = 600

# Codes from the 2024 Compendium: competitive soccer, casual soccer, jogging, walking
DEFAULT_ACTIVITY_CODES = ("15605", "15610", "12020", "17160")

_ITEM_FROM = """
    from item_year i
    join menu_item m  on m.menu_item_id = i.menu_item_id
    join restaurant r on r.restaurant_id = m.restaurant_id
"""


def list_restaurants(conn) -> pd.DataFrame:
    """Only restaurants that have at least one 2018 meal with calories."""
    return conn.query(
        """
    select r.restaurant_name
    from restaurant r
    where exists (
        select 1
        from menu_item m
        join item_year i on i.menu_item_id = m.menu_item_id
        where m.restaurant_id = r.restaurant_id
          and m.is_meal
          and i.year = :year
          and i.calories > 0)
    order by r.restaurant_name""",
        params={"year": YEAR},
        ttl=TTL,
    )


def list_items(conn, restaurant: str) -> pd.DataFrame:
    sql = (
        "select m.menu_item_id, i.item_name, i.calories"
        + _ITEM_FROM
        + """
    where r.restaurant_name = :r
      and i.year = :year
      and i.calories > 0
      and m.is_meal
    order by i.item_name, m.menu_item_id"""
    )
    return conn.query(sql, params={"r": restaurant, "year": YEAR}, ttl=TTL)


def search_activities(conn, term: str, limit: int = 20) -> pd.DataFrame:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return conn.query(
        """
    select activity_code, activity_description, met_value
    from activity
    where activity_description ilike :q
    order by (activity_description ilike :prefix) desc, met_value desc
    limit :lim""",
        params={"q": f"%{escaped}%", "prefix": f"{escaped}%", "lim": limit},
        ttl=TTL,
    )


def default_activities(conn) -> pd.DataFrame:
    codes = ", ".join(f"'{c}'" for c in DEFAULT_ACTIVITY_CODES)  # constants, not user input
    return conn.query(
        f"""
    select activity_code, activity_description, met_value
    from activity
    where activity_code in ({codes})
    order by met_value desc""",
        ttl=TTL,
    )


def chain_medians(conn) -> pd.DataFrame:
    sql = (
        """
    select r.restaurant_name,
           count(*) as items,
           round(percentile_cont(0.5) within group (order by i.calories)::numeric) as median_kcal"""
        + _ITEM_FROM
        + """
    join food_category c on c.food_category_id = m.food_category_id
    where i.year = :year
      and i.calories > 0
      and m.is_meal
      and c.category_name in ('Entrees', 'Burgers', 'Sandwiches', 'Pizza')
    group by r.restaurant_name
    having count(*) >= 20
    order by median_kcal desc"""
    )
    return conn.query(sql, params={"year": YEAR}, ttl=TTL)


def items_within_budget(
    conn, max_kcal: float, restaurant: str | None, limit: int = 50
) -> pd.DataFrame:
    restaurant_filter = "and r.restaurant_name = :r" if restaurant else ""
    sql = (
        "select r.restaurant_name, i.item_name, i.calories"
        + _ITEM_FROM
        + f"""
    where i.year = :year
      and i.calories > 0
      and m.is_meal
      and i.calories <= :max_kcal
      {restaurant_filter}
    order by i.calories desc, r.restaurant_name, i.item_name
    limit :lim"""
    )
    params = {"year": YEAR, "max_kcal": max_kcal, "lim": limit}
    if restaurant:
        params["r"] = restaurant
    return conn.query(sql, params=params, ttl=TTL)


CATEGORIES = (
    "Burgers", "Sandwiches", "Entrees", "Pizza", "Salads", "Appetizers & Sides",
    "Fried Potatoes", "Soup", "Baked Goods", "Desserts", "Beverages",
)


def budget_picks_per_chain(conn, max_kcal: float, category: str | None = None, limit: int = 12) -> pd.DataFrame:
    """One meal per chain: the largest that still fits the budget, so the Explore cards show
    variety instead of 50 rows from the same menu. `category` (a food_category name) narrows it."""
    category_filter = "and c.category_name = :cat" if category else ""
    sql = f"""
    select restaurant_name, item_name, calories, category_name
    from (
        select distinct on (r.restaurant_name)
               r.restaurant_name, i.item_name, i.calories, c.category_name
        from item_year i
        join menu_item m     on m.menu_item_id = i.menu_item_id
        join restaurant r    on r.restaurant_id = m.restaurant_id
        join food_category c on c.food_category_id = m.food_category_id
        where i.year = :year
          and i.calories > 0
          and m.is_meal
          and i.calories <= :max_kcal
          {category_filter}
        order by r.restaurant_name, i.calories desc, i.item_name
    ) best
    order by calories desc, restaurant_name
    limit :lim"""
    params = {"year": YEAR, "max_kcal": max_kcal, "lim": limit}
    if category:
        params["cat"] = category
    return conn.query(sql, params=params, ttl=TTL)


def coverage_by_year(conn) -> pd.DataFrame:
    """Calorie coverage per year, with two different shares on purpose.

    `with_calories` counts non-NULL values, which is the share the limitation note is
    about. `usable` counts values above zero, which is what every meal view actually
    requires (`calories > 0`). The two differ: some rows record 0 kcal, the schema
    allows it, and no other tab counts them anywhere. The Data quality tab exists to
    count what the others leave out, so it reports both.
    """
    return conn.query(
        """
    select year,
           count(*) as items,
           count(calories) as with_calories,
           count(*) filter (where calories = 0) as zero_calories,
           count(*) filter (where calories > 0) as usable,
           round(100.0 * count(calories) / count(*), 1) as pct_with_calories,
           round(100.0 * count(*) filter (where calories > 0) / count(*), 1) as pct_usable
    from item_year
    group by year
    order by year""",
        ttl=TTL,
    )


def meal_split(conn) -> pd.DataFrame:
    return conn.query(
        "select is_meal, count(*) as items from menu_item group by is_meal order by is_meal",
        ttl=TTL,
    )


def rejects_by_reason(conn) -> pd.DataFrame:
    return conn.query(
        """
    select source_table, reason, count(*) as rejected_rows
    from etl_rejects
    group by source_table, reason
    order by rejected_rows desc""",
        ttl=TTL,
    )


def tray_items(conn, ids) -> pd.DataFrame:
    """The distinct tray items with calories and the five nutrients we sum.
    The view repeats a row once per time the item was added; the SQL asks once per item."""
    distinct = sorted({int(i) for i in ids})
    sql = (
        """
    select m.menu_item_id, r.restaurant_name, i.item_name, i.calories,
           i.sodium, i.sugar, i.protein, i.total_fat, i.dietary_fiber"""
        + _ITEM_FROM
        + """
    where m.menu_item_id = any(:ids)
      and i.year = :year
      and i.calories > 0
      and m.is_meal
    order by m.menu_item_id"""
    )
    return conn.query(sql, params={"ids": distinct, "year": YEAR}, ttl=TTL)


def list_activity_groups(conn) -> pd.DataFrame:
    """The Compendium's major headings, with how many activities each holds."""
    return conn.query(
        """
    select major_heading, count(*) as activities
    from activity
    group by major_heading
    order by major_heading""",
        ttl=TTL,
    )


def activities_in_group(conn, heading: str) -> pd.DataFrame:
    return conn.query(
        """
    select activity_code, activity_description, met_value
    from activity
    where major_heading = :heading
    order by met_value desc, activity_description""",
        params={"heading": heading},
        ttl=TTL,
    )


def activity_by_code(conn, code: str) -> pd.DataFrame:
    return conn.query(
        """
    select activity_code, activity_description, met_value
    from activity
    where activity_code = :code""",
        params={"code": code},
        ttl=TTL,
    )


# ---- what changed between 2017 and 2018 -------------------------------------------------
#
# Four judgement calls, written once and shown on the page:
SIZE_RATIO = 3  # larger value at least this many times the smaller: a probable serving-size change
MOVE_KCAL = 50  # "moved" means at least this many kcal either way
MIN_PAIRED = 20  # a chain needs this many paired items before its average is shown
EXCLUDED_CHAIN = "Starbucks"  # 3,849 items in 2017 against 655 in 2018: a survey change, not a menu

# One row per item that has calories in both years. Written without greatest()/least() so the
# same text runs on PostgreSQL and on the SQLite database the tests use.
_PAIRS = """
with pairs as (
  select m.menu_item_id, r.restaurant_name, b.item_name,
         a.calories as kcal_2017, b.calories as kcal_2018,
         b.calories - a.calories as delta,
         (case when a.calories > b.calories then a.calories else b.calories end)
           >= :ratio * (case when a.calories < b.calories then a.calories else b.calories end)
           as size_change
  from menu_item m
  join restaurant r on r.restaurant_id = m.restaurant_id
  join item_year a on a.menu_item_id = m.menu_item_id and a.year = 2017 and a.calories > 0
  join item_year b on b.menu_item_id = m.menu_item_id and b.year = 2018 and b.calories > 0
  where m.is_meal
    and r.restaurant_name <> :excluded)
"""


def _pair_params(**extra) -> dict:
    return {"ratio": SIZE_RATIO, "excluded": EXCLUDED_CHAIN, **extra}


def change_summary(conn) -> pd.DataFrame:
    """One row of counts over every paired item, before the size rule is applied."""
    return conn.query(
        _PAIRS
        + """
select count(*) as pairs,
       count(*) filter (where delta = 0) as unchanged,
       count(*) filter (where delta > 0) as up,
       count(*) filter (where delta < 0) as down,
       count(*) filter (where abs(delta) >= :move) as moved,
       count(*) filter (where size_change) as size_changes,
       count(*) filter (where abs(delta) >= :move and not size_change) as moved_kept
from pairs""",
        params=_pair_params(move=MOVE_KCAL),
        ttl=TTL,
    )


def chain_changes(conn) -> pd.DataFrame:
    """Average change in kcal per chain over every paired item that is not a probable
    serving-size change, for chains with at least MIN_PAIRED such items."""
    return conn.query(
        _PAIRS
        + """
select restaurant_name, count(*) as items, round(avg(delta)) as avg_delta
from pairs
where not size_change
group by restaurant_name
having count(*) >= :min_items
order by avg_delta, restaurant_name""",
        params=_pair_params(min_items=MIN_PAIRED),
        ttl=TTL,
    )


def biggest_moves(conn, limit: int = 15) -> pd.DataFrame:
    """The largest changes that survive the size rule."""
    return conn.query(
        _PAIRS
        + """
select restaurant_name, item_name, kcal_2017, kcal_2018, delta
from pairs
where not size_change
order by abs(delta) desc, restaurant_name, item_name
limit :lim""",
        params=_pair_params(lim=limit),
        ttl=TTL,
    )


def size_changes(conn, limit: int = 15) -> pd.DataFrame:
    """The pairs the rule removed, largest change first, so the artefact is visible."""
    return conn.query(
        _PAIRS
        + """
select restaurant_name, item_name, kcal_2017, kcal_2018, delta
from pairs
where size_change
order by abs(delta) desc, restaurant_name, item_name
limit :lim""",
        params=_pair_params(lim=limit),
        ttl=TTL,
    )


# ---- foods readers typed in and chose to share (sql/08_user_food.sql) --------------------

SAVED_PER_HOUR = 30  # new submissions allowed in an hour, in total: a public page must not fill the table
SAVED_COLUMNS = "user_food_id, food_name, calories, sodium, total_fat, dietary_fiber, protein"


def list_saved_foods(conn) -> pd.DataFrame:
    """Foods the owner approved. Pending and rejected rows are never shown."""
    return conn.query(
        f"""
    select {SAVED_COLUMNS}
    from user_food
    where status = 'approved'
    order by food_name
    limit 200""",
        ttl=60,
    )


def saved_food(conn, food_id) -> pd.DataFrame:
    """One approved food by id: the status is checked again, so an id cannot be guessed."""
    return conn.query(
        f"""
    select {SAVED_COLUMNS}
    from user_food
    where user_food_id = :id and status = 'approved'""",
        params={"id": int(food_id)},
        ttl=60,
    )


def save_user_food(conn, food: dict) -> str:
    """Send one typed-in food for review. Returns "saved", "duplicate" or "busy".

    It lands as pending and nobody sees it until the owner approves it. `busy` means the hourly
    cap was reached. Every value is a bound parameter; the table's own CHECKs refuse bad values."""
    params = {
        "name": food["name"],
        "calories": float(food["calories"]),
        "sodium": food.get("sodium"),
        "total_fat": food.get("total_fat"),
        "dietary_fiber": food.get("dietary_fiber"),
        "protein": food.get("protein"),
        "cap": SAVED_PER_HOUR,
    }
    seen = conn.query(
        """
    select 1 as found
    from user_food
    where lower(btrim(food_name)) = lower(btrim(cast(:name as text))) and calories = cast(:calories as numeric)
    limit 1""",
        params={"name": params["name"], "calories": params["calories"]},
        ttl=0,
    )
    if not seen.empty:
        return "duplicate"
    rows = conn.write(
        """
    insert into user_food (food_name, calories, sodium, total_fat, dietary_fiber, protein)
    select cast(:name as text), cast(:calories as numeric), cast(:sodium as numeric), cast(:total_fat as numeric),
           cast(:dietary_fiber as numeric), cast(:protein as numeric)
    where (select count(*) from user_food where submitted_at > now() - interval '1 hour') < cast(:cap as integer)
    on conflict do nothing
    returning user_food_id""",
        params,
    )
    return "saved" if rows else "busy"
