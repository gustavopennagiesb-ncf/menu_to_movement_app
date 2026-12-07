"""The look of the app is native Streamlit now, so most of what used to be
tested here (hand-written HTML, hand-escaped text) no longer exists. What is
left is the one rule that is ours and not Streamlit's: how minutes are written.
`tests/test_app.py` checks that the cards and the hero actually render.
"""

import ui


def test_rounds_to_whole_minutes():
    assert ui.minutes_text(65.6) == "66"


def test_thousands_are_grouped():
    assert ui.minutes_text(3000) == "3,000"


def test_accent_comes_from_the_theme():
    # The theme file is the only place that sets the accent colour; if the key is
    # ever renamed, this fails instead of the app quietly going blue.
    assert ui.ACCENT.startswith("#") and len(ui.ACCENT) == 7


def test_a_tiny_value_shows_less_than_one_not_zero():
    assert ui.minutes_text(0.4) == "<1"


def test_half_a_minute_shows_less_than_one():
    # round(0.5) is 0 in Python, so this is the case the first guard missed
    assert ui.minutes_text(0.5) == "<1"


def test_zero_stays_zero():
    # an item with no calories is hidden by the queries, but if one ever gets here,
    # "0" is the honest answer and "<1" would be a lie
    assert ui.minutes_text(0) == "0"


def test_just_under_a_minute_rounds_as_usual():
    assert ui.minutes_text(0.8) == "1"
