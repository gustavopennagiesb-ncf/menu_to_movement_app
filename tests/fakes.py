import pandas as pd
from sqlalchemy.exc import OperationalError

SEARCHES = []  # every activity search term the fake database receives

# A host name and a user that must never reach the page: the real error text carries them
FAKE_HOST = "db.pausedproject.supabase.co"
FAKE_USER = "postgres.pausedproject"


class RecordingConn:
    """Stands in for st.connection("sql"): records every call, returns an empty frame."""

    def __init__(self):
        self.calls = []

    def query(self, sql, params=None, ttl=None):
        self.calls.append({"sql": sql, "params": params or {}, "ttl": ttl})
        return pd.DataFrame()

    @property
    def last(self):
        return self.calls[-1]


class AppFakeConn:
    """Returns small realistic frames, chosen by what the SQL asks for."""

    def query(self, sql, params=None, ttl=None):
        params = params or {}
        if "from restaurant r" in " ".join(sql.split()):
            return pd.DataFrame({"restaurant_name": ["BJ's Restaurant & Brewhouse", "McDonald's"]})
        if "r.restaurant_name = :r" in sql and "i.calories <= :max_kcal" not in sql and "i.item_name, i.calories" in sql.replace("\n", " ").replace("  ", " "):
            return pd.DataFrame(
                {
                    "menu_item_id": [1, 2],
                    "item_name": ["Big Mac", "Big Mac"],  # same name twice, different ids
                    "calories": [540.0, 560.0],
                }
            )
        if "activity_code in" in sql:
            # The real rows, read from Supabase, in the order the query returns them
            # (met_value desc). A Big Mac (540 kcal) at 70 kg costs 49, 62, 66 and 132
            # minutes with these values, which is the check in CLAUDE.md.
            return pd.DataFrame(
                {
                    "activity_code": ["15605", "12020", "15610", "17160"],
                    "activity_description": [
                        "Soccer, competitive",
                        "Jogging, general, self-selected pace",
                        "Soccer, casual, general (Taylor Code 540)",
                        "Walking for pleasure (Taylor Code 010)",
                    ],
                    "met_value": [9.5, 7.5, 7.0, 3.5],
                }
            )
        if "ilike" in sql:
            SEARCHES.append(params["q"])
            # like the real table: a stroller activity ranks above plain jogging by MET
            return pd.DataFrame(
                {
                    "activity_code": ["12595", "12020", "12030"],
                    "activity_description": [
                        "running, jogging stroller, outdoors, 6 mph",
                        "Jogging, general, self-selected pace",
                        "jogging, in place",
                    ],
                    "met_value": [11.5, 7.5, 8.0],
                }
            )
        if "percentile_cont" in sql:
            return pd.DataFrame(
                {
                    "restaurant_name": ["Hooters", "O'Charley's", "Zaxby's"],
                    "items": [30, 25, 40],
                    "median_kcal": [1220, 1035, 1000],
                }
            )
        if "i.calories <= :max_kcal" in sql:
            return pd.DataFrame(
                {
                    "restaurant_name": ["McDonald's", "Zaxby's"],
                    "item_name": ["Hamburger", "Chicken Wrap"],
                    "calories": [240.0, 200.0],
                }
            )
        if "group by year" in sql.replace("\n", " ") or "from item_year\n    group by year" in sql:
            return pd.DataFrame(
                {
                    "year": [2017, 2018],
                    "items": [29635, 25431],
                    "with_calories": [23455, 22091],
                    "pct_with_calories": [79.1, 86.9],
                }
            )
        if "from menu_item group by is_meal" in sql:
            return pd.DataFrame({"is_meal": [False, True], "items": [2021, 35816]})
        if "from etl_rejects" in sql:
            return pd.DataFrame(
                {
                    "source_table": ["stg_menustat"],
                    "reason": ["NON_MEAL_TOPPING"],
                    "rejected_rows": [10153],
                }
            )
        raise AssertionError(f"AppFakeConn: unexpected SQL: {sql}")


class EmptyConn(AppFakeConn):
    """Restaurant has no meals and no menu item fits the budget."""

    def query(self, sql, params=None, ttl=None):
        flat = " ".join(sql.split())
        if "i.calories <= :max_kcal" in flat:
            return pd.DataFrame(columns=["restaurant_name", "item_name", "calories"])
        if "r.restaurant_name = :r" in flat and "menu_item_id, i.item_name" in flat:
            return pd.DataFrame(columns=["menu_item_id", "item_name", "calories"])
        return super().query(sql, params, ttl)


class NoDefaultsConn(AppFakeConn):
    """The four default activities are missing from the database."""

    def query(self, sql, params=None, ttl=None):
        if "activity_code in" in sql:
            return pd.DataFrame(columns=["activity_code", "activity_description", "met_value"])
        return super().query(sql, params, ttl)


class OtherCoverageConn(AppFakeConn):
    """Calorie coverage unlike the real data, to prove the share is not hard-coded.

    60 of 200 item-years have no calorie value, so the app must say 30.0%."""

    def query(self, sql, params=None, ttl=None):
        if "group by year" in " ".join(sql.split()):
            return pd.DataFrame(
                {
                    "year": [2017, 2018],
                    "items": [100, 100],
                    "with_calories": [80, 60],
                    "pct_with_calories": [80.0, 60.0],
                }
            )
        return super().query(sql, params, ttl)


class TinyMealConn(AppFakeConn):
    """A meal of 10 kcal in 2018.

    It is still a meal: is_meal looks at the highest calorie value across years, so an
    item that was 500 kcal in 2017 and 10 kcal in 2018 passes the filter. At a high
    weight and a high MET it costs less than half a minute, which is where a card
    used to show "0 minutes"."""

    def query(self, sql, params=None, ttl=None):
        flat = " ".join(sql.split())
        if "r.restaurant_name = :r" in flat and "menu_item_id, i.item_name" in flat:
            return pd.DataFrame(
                {"menu_item_id": [7], "item_name": ["Side Salad"], "calories": [10.0]}
            )
        return super().query(sql, params, ttl)


class DownConn:
    """Every query fails the way a paused Supabase project fails.

    The Supabase free plan pauses a project after a week without use, and then the
    host name no longer resolves. psycopg2 puts the host and the user in the message,
    so this fake carries them too: the app must not show them on the page."""

    def query(self, sql, params=None, ttl=None):
        orig = Exception(
            f'could not translate host name "{FAKE_HOST}" to address: '
            f"nodename nor servname provided (user={FAKE_USER})"
        )
        raise OperationalError(sql, params or {}, orig)


class SlowQueryErrorConn(AppFakeConn):
    """The connection works but one query fails for a reason that is not the network."""

    def query(self, sql, params=None, ttl=None):
        if "percentile_cont" in sql:
            raise ValueError("relation \"food_category\" does not exist")
        return super().query(sql, params, ttl)
