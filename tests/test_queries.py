import re

import queries as q
from tests.fakes import RecordingConn

NAME = "BJ's Restaurant & Brewhouse"


def test_list_items_binds_restaurant():
    conn = RecordingConn()
    q.list_items(conn, NAME)
    assert conn.last["params"]["r"] == NAME
    assert NAME not in conn.last["sql"]


def test_list_items_filters_meal_and_calories():
    conn = RecordingConn()
    q.list_items(conn, NAME)
    sql = conn.last["sql"]
    assert "m.is_meal" in sql
    assert "calories > 0" in sql


def test_list_items_returns_item_id():
    conn = RecordingConn()
    q.list_items(conn, NAME)
    assert "menu_item_id" in conn.last["sql"].split("from")[0]


def test_search_activities_escapes_wildcards():
    conn = RecordingConn()
    q.search_activities(conn, "100%_x")
    assert conn.last["params"]["q"] == "%100\\%\\_x%"


def test_items_within_budget_optional_restaurant():
    conn = RecordingConn()
    q.items_within_budget(conn, 245.0, None)
    assert ":r" not in conn.last["sql"]
    q.items_within_budget(conn, 245.0, NAME)
    assert ":r" in conn.last["sql"]
    assert conn.last["params"]["r"] == NAME
    assert NAME not in conn.last["sql"]


def test_items_within_budget_limit_and_order():
    conn = RecordingConn()
    q.items_within_budget(conn, 245.0, None, limit=50)
    sql = conn.last["sql"].lower()
    assert "order by i.calories desc" in sql
    assert "m.is_meal" in sql and "calories > 0" in sql
    assert conn.last["params"]["lim"] == 50
    assert conn.last["params"]["max_kcal"] == 245.0


def test_data_quality_queries_unfiltered():
    """These three count what the other tabs leave out, so no row may be dropped.

    An aggregate `filter (where ...)` is allowed: it counts a subset of the rows while
    still reading all of them, which is how `coverage_by_year` reports both the rows with
    a value and the smaller number of rows above zero. A row-restricting WHERE is not.
    """
    for fn in (q.coverage_by_year, q.meal_split, q.rejects_by_reason):
        conn = RecordingConn()
        fn(conn)
        sql = conn.last["sql"]
        assert "is_meal =" not in sql and "m.is_meal" not in sql
        # drop every "filter (where ...)" and nothing restricting rows may be left
        row_filters = re.sub(r"filter\s*\(where[^)]*\)", "", sql, flags=re.I)
        assert "where" not in row_filters.lower(), row_filters


def test_default_activities_and_chain_medians_use_meal_filter_where_needed():
    conn = RecordingConn()
    q.chain_medians(conn)
    assert "m.is_meal" in conn.last["sql"]
    assert conn.last["params"]["year"] == q.YEAR


def test_every_query_sets_ttl():
    conn = RecordingConn()
    q.list_restaurants(conn)
    q.list_items(conn, NAME)
    q.search_activities(conn, "jog")
    q.default_activities(conn)
    q.chain_medians(conn)
    q.items_within_budget(conn, 100.0, None)
    q.coverage_by_year(conn)
    q.meal_split(conn)
    q.rejects_by_reason(conn)
    assert len(conn.calls) == 9
    assert all(c["ttl"] for c in conn.calls)


def test_list_restaurants_only_those_with_2018_meals():
    conn = RecordingConn()
    q.list_restaurants(conn)
    sql = conn.last["sql"]
    assert "exists" in sql.lower()
    assert "m.is_meal" in sql and "calories > 0" in sql
    assert conn.last["params"]["year"] == q.YEAR


def test_search_ranks_prefix_matches_before_high_met():
    conn = RecordingConn()
    q.search_activities(conn, "jogging")
    sql = " ".join(conn.last["sql"].lower().split())
    assert "order by (activity_description ilike :prefix) desc, met_value desc" in sql
    assert conn.last["params"]["prefix"] == "jogging%"


# ---- tray and activity groups ---------------------------------------------------------


def test_tray_items_binds_the_ids_and_keeps_the_meal_rules():
    conn = RecordingConn()
    q.tray_items(conn, [1, 1, 2])
    call = conn.last
    assert call["params"]["ids"] == [1, 2]  # one row per distinct item; the view counts repeats
    assert call["params"]["year"] == q.YEAR
    assert call["ttl"] == q.TTL
    flat = " ".join(call["sql"].split())
    assert "= any(:ids)" in flat and "m.is_meal" in flat and "i.calories > 0" in flat
    assert "1, 2" not in flat  # ids never written into the SQL text


def test_activity_groups_and_their_activities_are_bound_and_cached():
    conn = RecordingConn()
    q.list_activity_groups(conn)
    assert conn.last["ttl"] == q.TTL
    q.activities_in_group(conn, "bicycling'; drop table activity; --")
    assert conn.last["params"] == {"heading": "bicycling'; drop table activity; --"}
    assert "drop table" not in conn.last["sql"]
    assert conn.last["ttl"] == q.TTL


# ---- what changed: the rule, run on a small SQLite database -----------------------------

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

import dash_data


@pytest.fixture
def two_years():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    pd.DataFrame({"restaurant_id": [1, 2, 3], "restaurant_name": ["Pizza Co", "Grill", "Starbucks"]}).to_sql(
        "restaurant", engine, index=False)
    ids = list(range(1, 9))
    pd.DataFrame(
        {
            "menu_item_id": ids,
            "restaurant_id": [1, 2, 2, 2, 2, 2, 3, 2],
            "is_meal": [1, 1, 1, 1, 1, 1, 1, 0],
        }
    ).to_sql("menu_item", engine, index=False)
    rows = [  # (item, year, name, calories)
        (1, 2017, "Pizza", 2680), (1, 2018, "Pizza", 330),     # a whole pizza became a slice
        (2, 2017, "Burger", 800), (2, 2018, "Burger", 700),    # moved 100, kept
        (3, 2017, "Fries", 400), (3, 2018, "Fries", 400),      # unchanged
        (4, 2017, "Salad", 300), (4, 2018, "Salad", 320),      # moved 20, kept, under 50
        (5, 2017, "Wrap", None), (5, 2018, "Wrap", 500),       # no 2017 calories: no pair
        (6, 2017, "Soup", 0), (6, 2018, "Soup", 150),          # zero kcal is not a value: no pair
        (7, 2017, "Latte", 200), (7, 2018, "Latte", 220),      # Starbucks: excluded
        (8, 2017, "Topping", 100), (8, 2018, "Topping", 90),   # not a meal: excluded
    ]
    pd.DataFrame(rows, columns=["menu_item_id", "year", "item_name", "calories"]).to_sql(
        "item_year", engine, index=False)
    return dash_data.SqlConnection(engine)


def test_the_summary_counts_pairs_and_the_size_rule_removes_one(two_years):
    row = q.change_summary(two_years).iloc[0]
    assert int(row["pairs"]) == 4  # pizza, burger, fries, salad
    assert (int(row["unchanged"]), int(row["up"]), int(row["down"])) == (1, 1, 2)
    assert int(row["moved"]) == 2  # pizza (2,350 down) and burger (100 down)
    assert int(row["size_changes"]) == 1
    assert int(row["moved_kept"]) == 1  # the burger only


def test_the_pizza_is_a_size_change_not_a_menu_change(two_years):
    removed = q.size_changes(two_years)
    assert removed["item_name"].tolist() == ["Pizza"]
    kept = q.biggest_moves(two_years)
    assert "Pizza" not in kept["item_name"].tolist()
    assert kept.iloc[0]["item_name"] == "Burger" and int(kept.iloc[0]["delta"]) == -100


def test_chain_averages_use_every_kept_pair_and_need_enough_of_them(two_years, monkeypatch):
    assert q.chain_changes(two_years).empty  # three kept pairs is far below 20
    monkeypatch.setattr(q, "MIN_PAIRED", 3)
    got = q.chain_changes(two_years)
    assert got["restaurant_name"].tolist() == ["Grill"]
    assert int(got.iloc[0]["items"]) == 3
    assert int(got.iloc[0]["avg_delta"]) == -27  # (-100 + 0 + 20) / 3, over every kept pair


def test_the_pair_queries_bind_their_judgement_calls_and_cache():
    conn = RecordingConn()
    q.change_summary(conn)
    assert conn.last["params"]["ratio"] == q.SIZE_RATIO == 3
    assert conn.last["params"]["move"] == q.MOVE_KCAL == 50
    assert conn.last["params"]["excluded"] == "Starbucks" and conn.last["ttl"] == q.TTL
    assert "Starbucks" not in conn.last["sql"]


def test_budget_picks_per_chain_binds_the_category():
    conn = RecordingConn()
    q.budget_picks_per_chain(conn, 500.0, "Burgers")
    assert conn.last["params"]["cat"] == "Burgers"
    assert "distinct on (r.restaurant_name)" in conn.last["sql"]
    q.budget_picks_per_chain(conn, 500.0)
    assert "cat" not in conn.last["params"]
