"""Pure calculations for Menu to Movement (no Streamlit, no database)."""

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
