import pytest

from calc import (
    GAME_MINUTES,
    game_equivalent,
    max_kcal_for_budget,
    minutes_needed,
    pct_without_calories,
)


def test_minutes_needed():
    # 560 kcal at MET 8 and 70 kg: 560 / (8 * 70) * 60 = 60 minutes
    assert minutes_needed(560, 8, 70) == 60


def test_big_mac_jogging():
    # Big Mac 2018 (about 540 kcal), jogging MET 7, 70 kg -> about 66 minutes
    assert round(minutes_needed(540, 7, 70)) == 66


def test_max_kcal_for_budget():
    assert max_kcal_for_budget(7, 70, 30) == 245


def test_budget_roundtrip():
    kcal = max_kcal_for_budget(8, 70, 45)
    assert minutes_needed(kcal, 8, 70) == pytest.approx(45)


def test_game_minutes_constant():
    assert GAME_MINUTES == 90


def test_game_equivalent_percent():
    assert game_equivalent(45) == "about 50% of a 90-minute soccer game"


def test_game_equivalent_many():
    assert game_equivalent(180) == "about 2.0 soccer games (90 minutes each)"


def test_game_equivalent_zero():
    assert game_equivalent(0) == "less than 1% of a 90-minute soccer game"


def test_pct_without_calories():
    # the real figure: 9,520 of 55,066 item-years have no calorie value
    assert round(pct_without_calories(55066, 45546), 1) == 17.3


def test_pct_without_calories_when_every_row_has_one():
    assert pct_without_calories(100, 100) == 0


def test_pct_without_calories_with_no_rows_at_all():
    # an empty table must not raise ZeroDivisionError on the Data quality tab
    assert pct_without_calories(0, 0) == 0


def test_weight_limits_and_large_values_do_not_fail():
    # Slider limits (40 and 150 kg) and a very large meal walking (MET 3.5)
    assert minutes_needed(3000, 3.5, 40) > minutes_needed(3000, 3.5, 150) > 0
    assert game_equivalent(minutes_needed(3000, 3.5, 40)).startswith("about")


# ---- the tray ----------------------------------------------------------------------------

import math

import pandas as pd

from calc import DAILY_VALUES, tray_nutrients, walk_km


def tray_frame(**overrides):
    base = {
        "calories": [540.0],
        "sodium": [1150.0],
        "sugar": [9.0],
        "protein": [25.0],
        "total_fat": [28.0],
        "dietary_fiber": [3.0],
    }
    base.update(overrides)
    return pd.DataFrame(base)


def by_name(frame):
    return tray_nutrients(frame).set_index("nutrient")


def test_walking_distance_is_speed_times_time():
    assert walk_km(60) == 5.0
    assert walk_km(0) == 0.0


def test_one_item_sums_to_itself_and_has_a_share_of_the_daily_value():
    got = by_name(tray_frame())
    assert got.loc["sodium", "total"] == 1150.0
    assert got.loc["sodium", "pct_daily"] == 50.0
    assert got.loc["sodium", "daily_value"] == DAILY_VALUES["sodium"]
    assert got.loc["sodium", "counted"] == 1 and got.loc["sodium", "left_out"] == 0


def test_sugar_has_no_daily_value_because_the_column_is_total_sugar():
    got = by_name(tray_frame())
    assert got.loc["sugar", "total"] == 9.0
    assert math.isnan(got.loc["sugar", "pct_daily"])


def test_a_missing_nutrient_is_counted_out_not_added_as_zero():
    frame = tray_frame(
        calories=[540.0, 300.0],
        sodium=[1000.0, None],
        sugar=[9.0, 1.0],
        protein=[25.0, 10.0],
        total_fat=[28.0, 5.0],
        dietary_fiber=[3.0, 1.0],
    )
    got = by_name(frame)
    assert got.loc["sodium", "total"] == 1000.0
    assert got.loc["sodium", "counted"] == 1
    assert got.loc["sodium", "left_out"] == 1
    assert got.loc["sugar", "counted"] == 2


def test_impossible_protein_is_left_out_of_protein_only():
    frame = tray_frame(calories=[300.0], protein=[200.0])  # 200 g of protein is 800 kcal
    got = by_name(frame)
    assert got.loc["protein", "total"] == 0.0
    assert got.loc["protein", "left_out"] == 1
    assert got.loc["sodium", "counted"] == 1


def test_an_empty_tray_totals_zero():
    got = by_name(tray_frame().iloc[0:0])
    assert (got["total"] == 0).all() and (got["counted"] == 0).all()


def test_walk_steps_rounds_to_500_and_never_shows_zero_for_a_real_walk():
    from calc import walk_steps

    assert walk_steps(132) == 13000   # Big Mac at 70 kg: 132 min of walking
    assert walk_steps(1) == 500
    assert walk_steps(0) == 0
