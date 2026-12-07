"""Pure calculations for Menu to Movement (no Streamlit, no database)."""

import pandas as pd

GAME_MINUTES = 90  # length of a soccer game, used for the "equivalent" sentence


def minutes_needed(kcal: float, met: float, weight_kg: float) -> float:
    """Minutes of exercise to burn `kcal` (gross estimate)."""
    return kcal / (met * weight_kg) * 60


def max_kcal_for_budget(met: float, weight_kg: float, minutes: float) -> float:
    """Largest meal (kcal) that `minutes` of an activity can burn."""
    return met * weight_kg * minutes / 60


def pct_without_calories(items: int, with_calories: int) -> float:
    """Share of item-years with no calorie value, as a percentage.

    Returns 0 for an empty table instead of raising, so the Data quality tab
    still renders against a database that has not been loaded yet."""
    if items <= 0:
        return 0.0
    return (items - with_calories) / items * 100


def game_equivalent(minutes: float) -> str:
    """Plain-language comparison of `minutes` with one soccer game."""
    pct = minutes / GAME_MINUTES * 100
    if pct < 1:
        return f"less than 1% of a {GAME_MINUTES}-minute soccer game"
    if pct >= 200:
        games = minutes / GAME_MINUTES
        return f"about {games:.1f} soccer games ({GAME_MINUTES} minutes each)"
    return f"about {round(pct)}% of a {GAME_MINUTES}-minute soccer game"


# ---- the tray: a whole order, not one item -----------------------------------------------

# Daily reference values for adults (FDA). A labelled assumption, written here once and
# named on the page. Sugar has none: the column is total sugar, the FDA value is for
# added sugar, so the page shows grams only.
DAILY_VALUES = {"sodium": 2300.0, "total_fat": 78.0, "dietary_fiber": 28.0, "protein": 50.0}

NUTRIENTS = ("sodium", "sugar", "protein", "total_fat", "dietary_fiber")

WALK_KMH = 5.0  # labelled assumption: a steady walk, independent of the Compendium MET


STEPS_PER_MIN = 100  # labelled assumption: about 100 steps a minute at a steady walk


def walk_steps(minutes: float) -> int:
    """Steps taken walking for `minutes`, rounded to the nearest 500 so it never looks precise."""
    if minutes <= 0:
        return 0
    return max(500, int(round(minutes * STEPS_PER_MIN / 500.0)) * 500)


def walk_km(minutes: float) -> float:
    """Distance covered by walking for `minutes` at WALK_KMH."""
    return minutes / 60 * WALK_KMH


def tray_nutrients(frame: pd.DataFrame) -> pd.DataFrame:
    """Sum each nutrient over the tray, and say what could not be counted.

    A missing value is never a zero: that item is counted in `left_out`. Protein that
    fails the plausibility rule `protein * 4 <= calories` (CLAUDE.md) is left out too.
    Columns: nutrient, total, counted, items, left_out, daily_value, pct_daily.
    """
    rows = []
    items = len(frame)
    for name in NUTRIENTS:
        values = pd.to_numeric(frame[name], errors="coerce") if items else pd.Series(dtype=float)
        usable = values.notna()
        if name == "protein" and items:
            usable &= values * 4 <= pd.to_numeric(frame["calories"], errors="coerce")
        total = float(values[usable].sum()) if items else 0.0
        counted = int(usable.sum()) if items else 0
        daily = DAILY_VALUES.get(name)
        rows.append(
            {
                "nutrient": name,
                "total": total,
                "counted": counted,
                "items": items,
                "left_out": items - counted,
                "daily_value": daily if daily is not None else float("nan"),
                "pct_daily": total / daily * 100 if daily else float("nan"),
            }
        )
    return pd.DataFrame(rows)
