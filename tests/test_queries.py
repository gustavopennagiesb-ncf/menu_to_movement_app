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
