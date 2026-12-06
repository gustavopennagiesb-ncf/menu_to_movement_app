from streamlit.testing.v1 import AppTest

SCRIPT = """
import app
from tests.fakes import AppFakeConn
app.main(AppFakeConn())
"""


def run():
    at = AppTest.from_string(SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def all_markdown(at):
    return " ".join(m.value for m in at.markdown)


def test_four_tabs_in_order():
    at = run()
    assert [t.label for t in at.tabs] == ["Meal", "Compare chains", "Explore", "Data quality"]


def test_meal_tab_cards_and_hero():
    md = all_markdown(run())
    assert "Big Mac" in md
    assert "BJ&#x27;s Restaurant &amp; Brewhouse" in md or "BJ's Restaurant" in md
    # 540 kcal, 70 kg: jogging (MET 7) = 66 minutes
    assert ">66<" in md
    # walking (MET 3.5) = 132 minutes
    assert ">132<" in md


def test_duplicate_item_names_are_both_selectable():
    at = run()
    item_select = [s for s in at.selectbox if s.label == "Menu item"][0]
    assert len(item_select.options) == 2
    item_select.select(2).run()
    assert not at.exception
    assert "560 kcal" in all_markdown(at)


def test_weight_change_updates_cards():
    at = run()
    at.sidebar.slider[0].set_value(40).run()
    assert not at.exception
    # 540 kcal, 40 kg, jogging MET 7 = 116 minutes
    assert ">116<" in all_markdown(at)


def test_data_quality_tab_numbers():
    values = [m.value for m in run().metric]
    assert "35,824" in values and "2,013" in values
    assert "10,153" in values  # total rejected rows


def test_explore_ceiling_and_results():
    at = run()
    values = [m.value for m in at.metric]
    # jogging MET 7, 70 kg, 30 minutes -> 245 kcal ceiling
    assert "245 kcal" in values


EMPTY_SCRIPT = """
import app
from tests.fakes import EmptyConn
app.main(EmptyConn())
"""


def test_empty_states_show_messages_not_errors():
    at = AppTest.from_string(EMPTY_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("No meals with calorie data" in w.value for w in at.warning)
    assert any("No menu item fits this budget" in i.value for i in at.info)
    # the other tabs still render
    assert [t.label for t in at.tabs] == ["Meal", "Compare chains", "Explore", "Data quality"]


def test_extreme_weights_render():
    at = run()
    for kg in (40, 150):
        at.sidebar.slider[0].set_value(kg).run()
        assert not at.exception


def test_explore_defaults_to_plain_jogging_not_the_highest_met_match():
    at = run()
    pick = [s for s in at.selectbox if s.label == "Pick one"][0]
    assert pick.value == "12020"
    # jogging MET 7.0, 70 kg, 30 minutes -> 245 kcal (the stroller row would give 402)
    assert "245 kcal" in [m.value for m in at.metric]


def test_searched_activities_get_unique_labels():
    import pandas as pd

    import app

    acts = pd.DataFrame(
        {
            "activity_code": ["01010", "01011", "01015"],
            "activity_description": ["bicycling, leisure", "bicycling, mountain", "bicycling, racing"],
            "met_value": [4.0, 8.5, 10.0],
        }
    )
    out = app._with_minutes(acts, 540, 70)
    assert out["activity"].is_unique


def test_meal_search_accepts_comma_separated_terms():
    from tests import fakes

    fakes.SEARCHES.clear()
    at = run()
    fakes.SEARCHES.clear()
    box = [t for t in at.text_input if t.label.startswith("Add activities")][0]
    box.input("cycling, swimming").run()
    assert not at.exception
    assert "%cycling%" in fakes.SEARCHES and "%swimming%" in fakes.SEARCHES
    assert "%cycling, swimming%" not in fakes.SEARCHES
    assert not any("No activity found" in i.value for i in at.info)


NO_DEFAULTS_SCRIPT = """
import app
from tests.fakes import NoDefaultsConn
app.main(NoDefaultsConn())
"""


def test_missing_default_activities_show_message_not_error():
    at = AppTest.from_string(NO_DEFAULTS_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("default activities" in w.value for w in at.warning)
    assert [t.label for t in at.tabs] == ["Meal", "Compare chains", "Explore", "Data quality"]


def test_blank_explore_search_asks_for_an_activity():
    at = run()
    explore_box = [t for t in at.text_input if t.label == "Activity"][0]
    explore_box.set_value("   ").run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Type an activity" in i.value for i in at.info)
