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

    saved = [  # what the owner approved: user_food rows with status 'approved'
        (7, "Monster Energy", 210.0, 370.0, 0.0, 0.0, 0.0),
        (9, "Mystery bar", 190.0, None, 8.0, None, 5.0),
    ]
    writes = []  # every write the app sends: (sql, params)
    write_answer = [(11,)]  # what an insert returns: one id, or nothing when it was refused
    duplicate = False

    def write(self, sql, params=None):
        self.writes.append((sql, params or {}))
        return list(self.write_answer)

    def query(self, sql, params=None, ttl=None):
        params = params or {}
        flat_sql = " ".join(sql.split())
        if "from user_food" in flat_sql:
            cols = ["user_food_id", "food_name", "calories", "sodium", "total_fat", "dietary_fiber", "protein"]
            if "limit 1" in flat_sql:  # the duplicate check
                return pd.DataFrame({"found": [1]}) if self.duplicate else pd.DataFrame({"found": []})
            rows = [r for r in self.saved if "user_food_id = :id" not in flat_sql or r[0] == params.get("id")]
            return pd.DataFrame(rows, columns=cols)
        if "with pairs as" in flat_sql:
            if "filter (where delta = 0)" in flat_sql:
                return pd.DataFrame([{"pairs": 13577, "unchanged": 8553, "up": 2494, "down": 2530,
                                      "moved": 2105, "size_changes": 94, "moved_kept": 2012}])
            if "group by restaurant_name" in flat_sql:
                deltas = list(range(-120, 130, 10))  # 25 chains, from -120 to +120
                return pd.DataFrame({"restaurant_name": [f"Chain {i:02d}" for i in range(len(deltas))],
                                     "items": [30 + i for i in range(len(deltas))], "avg_delta": deltas})
            cols = ["restaurant_name", "item_name", "kcal_2017", "kcal_2018", "delta"]
            if "where size_change order" in flat_sql:
                return pd.DataFrame([("Little Caesars", "3 Meat Treat Pizza", 2680.0, 330.0, -2350.0),
                                     ("Dairy Queen", "Oreo Blizzard Cake, 10 in", 560.0, 6870.0, 6310.0)], columns=cols)
            return pd.DataFrame([("Famous Dave's", "Feast For Two", 2200.0, 4200.0, 2000.0),
                                 ("Joe's Crab Shack", "Steamer Steampot", 2025.0, 850.0, -1175.0)], columns=cols)
        if "= any(:ids)" in flat_sql:
            table = {
                1: ("McDonald's", "Big Mac", 540.0, 1010.0, 9.0, 25.0, 28.0, 3.0),
                2: ("McDonald's", "Big Mac", 560.0, None, 9.0, 200.0, 30.0, 3.0),  # no sodium; impossible protein
            }
            rows = [(i,) + table[i] for i in params["ids"] if i in table]
            return pd.DataFrame(
                rows,
                columns=["menu_item_id", "restaurant_name", "item_name", "calories", "sodium", "sugar",
                         "protein", "total_fat", "dietary_fiber"],
            )
        if "group by major_heading" in flat_sql:
            return pd.DataFrame({"major_heading": ["bicycling", "dancing"], "activities": [20, 12]})
        if "where major_heading = :heading" in flat_sql:
            return pd.DataFrame(
                {"activity_code": ["01010", "01015"],
                 "activity_description": ["bicycling, mountain, uphill", "bicycling, leisure"],
                 "met_value": [14.0, 4.0]}
            )
        if "where activity_code = :code" in flat_sql:
            return pd.DataFrame(
                {"activity_code": [params["code"]], "activity_description": ["bicycling, leisure"],
                 "met_value": [4.0]}
            )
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
        if "distinct on (r.restaurant_name)" in sql:
            return pd.DataFrame(
                {
                    "restaurant_name": ["McDonald's", "Zaxby's"],
                    "item_name": ["Hamburger", "Chicken Wrap"],
                    "calories": [240.0, 200.0],
                    "category_name": ["Burgers", "Sandwiches"],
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
                    "zero_calories": [692, 884],
                    "usable": [22763, 21207],
                    "pct_with_calories": [79.1, 86.9],
                    "pct_usable": [76.8, 83.4],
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
            return pd.DataFrame(columns=["restaurant_name", "item_name", "calories", "category_name"])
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
                    "zero_calories": [0, 0],
                    "usable": [80, 60],
                    "pct_with_calories": [80.0, 60.0],
                    "pct_usable": [80.0, 60.0],
                }
            )
        return super().query(sql, params, ttl)


class BadPasswordConn:
    """The server answered and refused the credentials: host and port are right."""

    def query(self, sql, params=None, ttl=None):
        raise OperationalError(
            "select 1",
            {},
            Exception(
                f'connection to server at "{FAKE_HOST}", port 5432 failed: FATAL: '
                f'password authentication failed for user "{FAKE_USER}"'
            ),
        )


class CountingBadPasswordConn:
    """Refuses every attempt and counts them, so a test can prove we stop trying."""

    def __init__(self):
        self.attempts = 0

    def query(self, sql, params=None, ttl=None):
        self.attempts += 1
        raise OperationalError(
            "select 1", {}, Exception("FATAL: password authentication failed for user")
        )


class QueryTimeoutConn:
    """Connects, then never answers: the query is cancelled by statement_timeout.

    This is the failure connect_timeout does not catch, because the socket opened."""

    def query(self, sql, params=None, ttl=None):
        raise OperationalError(
            "select 1",
            {},
            Exception("canceling statement due to statement timeout"),
        )


class SameLabelConn(AppFakeConn):
    """Two different items with the same name AND the same calorie value.

    This is what makes a selector ambiguous: the label the app builds is the same for
    both, so without the id a reader cannot tell them apart or get back to the other."""

    def query(self, sql, params=None, ttl=None):
        flat = " ".join(sql.split())
        if "r.restaurant_name = :r" in flat and "menu_item_id, i.item_name" in flat:
            return pd.DataFrame(
                {
                    "menu_item_id": [7, 9],
                    "item_name": ["Onion Rings", "Onion Rings"],
                    "calories": [410.0, 410.0],
                }
            )
        return super().query(sql, params, ttl)


class ZeroCalorieConn(AppFakeConn):
    """Half of the item-years that have a calorie value record it as exactly 0 kcal.

    Nothing is NULL here, so "with a calorie value" is 100%, while the share the other
    tabs can actually use (`calories > 0`) is 50%. The tab must not report the first
    number as if it were the second."""

    def query(self, sql, params=None, ttl=None):
        if "group by year" in " ".join(sql.split()):
            return pd.DataFrame(
                {
                    "year": [2017, 2018],
                    "items": [100, 100],
                    "with_calories": [100, 100],
                    "zero_calories": [50, 50],
                    "usable": [50, 50],
                    "pct_with_calories": [100.0, 100.0],
                    "pct_usable": [50.0, 50.0],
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
