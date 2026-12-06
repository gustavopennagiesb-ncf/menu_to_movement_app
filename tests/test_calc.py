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
