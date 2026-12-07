"""The Dash app, tested without a database.

The views are plain functions, so most tests call one with a fake connection and read the
component tree it returns. A few go through Flask's test client instead, to prove that the
callbacks are wired to the right inputs and outputs, which no call to a view can show.
"""

import inspect
import json
from pathlib import Path

import pandas as pd
import pytest
from dash import dcc, html
from dash.development.base_component import Component

import app_dash
import dash_views as views
import queries as q
from tests.fakes import (
    AppFakeConn,
    BadPasswordConn,
    DownConn,
    QueryTimeoutConn,
    SameLabelConn,
    SlowQueryErrorConn,
    TinyMealConn,
    FAKE_HOST,
    FAKE_USER,
)


# ---- reading a component tree ------------------------------------------------------------


def walk(node):
    """Every component in a tree, depth first."""
    if isinstance(node, Component):
        yield node
        yield from walk(getattr(node, "children", None))
    elif isinstance(node, (list, tuple)):
        for child in node:
            yield from walk(child)


def text_of(node) -> str:
    """All the text a reader would see, with the pieces joined by spaces."""
    parts = []
    if isinstance(node, str):
        parts.append(node)
    elif isinstance(node, (list, tuple)):
        parts += [text_of(c) for c in node]
    elif isinstance(node, Component):
        parts.append(text_of(getattr(node, "children", None)))
    return " ".join(p for p in parts if p)


def cards(tree) -> dict:
    """{activity: minutes as shown} from the result cards, so a number is tied to its activity."""
    out = {}
    for node in walk(tree):
        if isinstance(node, html.Div) and "m2m-result" in (getattr(node, "className", None) or ""):
            label, value = node.children[:2]
            number = value.children[0].children
            name = label.children
            if isinstance(name, list):  # [icon, " ", name]: the icon is decoration, keep the name
                name = name[-1]
            out[name] = number
    return out


def figures(tree):
    return [n.figure for n in walk(tree) if isinstance(n, dcc.Graph)]


# ---- Meal --------------------------------------------------------------------------------


def test_big_mac_at_70_kg_gives_the_verified_minutes():
    tree = views.meal_result(AppFakeConn(), "McDonald's", 1, 70)
    assert cards(tree) == {
        "Competitive soccer": "49",
        "Jogging": "62",
        "Casual soccer": "66",
        "Walking": "132",
    }


def test_a_lighter_person_needs_longer():
    # 540 kcal, 40 kg, jogging MET 7.5 = 108 minutes
    assert cards(views.meal_result(AppFakeConn(), "McDonald's", 1, 40))["Jogging"] == "108"


def test_the_hero_names_the_chain_the_item_and_the_calories():
    text = text_of(views.meal_result(AppFakeConn(), "McDonald's", 1, 70))
    assert "McDonald's" in text and "Big Mac" in text and "540 kcal" in text


def test_a_tiny_meal_shows_less_than_one_minute_not_zero():
    # 10 kcal, 150 kg, competitive soccer (MET 9.5) is well under half a minute
    tree = views.meal_result(TinyMealConn(), "BJ's Restaurant & Brewhouse", 7, 150)
    assert cards(tree)["Competitive soccer"] == "<1"
    assert "0" not in cards(tree).values()


def test_the_caption_says_one_minute_not_one_minutes():
    text = text_of(views.meal_result(TinyMealConn(), "BJ's Restaurant & Brewhouse", 7, 70))
    assert "Jogging for 1 minute is" in text
    assert "1 minutes" not in text


def test_extra_activities_are_added_as_cards():
    plain = views.meal_result(AppFakeConn(), "McDonald's", 1, 70)
    extra = views.meal_result(AppFakeConn(), "McDonald's", 1, 70, "jogging")
    assert len(cards(extra)) > len(cards(plain))
    assert "your pick" in text_of(extra) and "your pick" not in text_of(plain)


def test_each_activity_card_shows_its_effort_and_the_shortest_comes_first():
    tree = views.meal_result(AppFakeConn(), "McDonald's", 1, 70)
    assert list(cards(tree)) == ["Competitive soccer", "Jogging", "Casual soccer", "Walking"]
    assert "MET 7.5" in text_of(tree) and "about 2 h 12 min" in text_of(tree)


def test_a_search_with_no_match_says_so_and_keeps_the_defaults():
    class NoMatch(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            if "ilike" in sql:
                return pd.DataFrame(columns=["activity_code", "activity_description", "met_value"])
            return super().query(sql, params, ttl)

    tree = views.meal_result(NoMatch(), "McDonald's", 1, 70, "zzz")
    assert "No activity found" in text_of(tree)
    assert len(cards(tree)) == 4


def test_the_item_dropdown_starts_on_the_big_mac_at_mcdonalds():
    options, value = views.meal_item_options(AppFakeConn(), "McDonald's")
    assert value == 1 and len(options) == 2


def test_another_restaurant_starts_on_its_first_item():
    items = pd.DataFrame({"menu_item_id": [9, 8], "item_name": ["Whopper", "Fries"], "calories": [660.0, 380.0]})
    assert views.pick_default_item(items, "Burger King") == 9
    assert views.pick_default_item(items.iloc[0:0], "Burger King") is None


def test_two_items_that_look_the_same_stay_apart_in_the_dropdown():
    options, _ = views.meal_item_options(SameLabelConn(), "McDonald's")
    labels = [o["label"] for o in options]
    assert len(labels) == 2 and len(set(labels)) == 2


def test_no_item_yet_shows_nothing_rather_than_a_message():
    assert text_of(views.meal_result(AppFakeConn(), "McDonald's", None, 70)) == ""


def test_an_unknown_item_asks_for_a_pick():
    assert "Pick a menu item" in text_of(views.meal_result(AppFakeConn(), "McDonald's", 999, 70))


def test_names_with_markup_are_shown_as_text_not_parsed():
    class Tricky(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            if "menu_item_id, i.item_name" in " ".join(sql.split()):
                return pd.DataFrame({"menu_item_id": [3], "item_name": ["<b>Mac</b> & Cheese"], "calories": [600.0]})
            return super().query(sql, params, ttl)

    tree = views.meal_result(Tricky(), "McDonald's", 3, 70)
    assert "<b>Mac</b> & Cheese" in text_of(tree)


# ---- Compare chains ----------------------------------------------------------------------


def test_compare_ranks_the_chains_and_shows_both_ends():
    tree = views.compare_result(AppFakeConn(), "12020", 70)
    text = text_of(tree)
    assert "minutes of jogging" in text
    assert "Highest" in text and "Lowest" in text
    ys = list(figures(tree)[0].data[0].y)
    assert ys[0] == "Hooters"  # the most minutes, on top
    # 1,220 kcal at 70 kg and MET 7.5 is 139 minutes
    assert list(figures(tree)[0].data[0].x)[0] == 139


def test_compare_picks_the_activity_the_reader_chose():
    soccer = list(figures(views.compare_result(AppFakeConn(), "15605", 70))[0].data[0].x)[0]
    walking = list(figures(views.compare_result(AppFakeConn(), "17160", 70))[0].data[0].x)[0]
    assert walking > soccer


# ---- Explore -----------------------------------------------------------------------------


def test_explore_gives_the_largest_meal_a_budget_can_burn():
    tree = views.explore_result(AppFakeConn(), "jogging", "12020", 30, "All", 70)
    assert "262 kcal" in text_of(tree)  # 7.5 x 70 x 30 / 60


def test_explore_activity_options_start_on_jogging():
    options, value = views.explore_activity_options(AppFakeConn(), "jogging")
    assert value == "12020" and len(options) == 3


def test_an_empty_search_gives_no_options():
    assert views.explore_activity_options(AppFakeConn(), "   ") == ([], None)


def test_explore_waits_for_the_activity_list_instead_of_complaining():
    assert text_of(views.explore_result(AppFakeConn(), "jogging", None, 30, "All", 70)) == ""


def test_explore_with_no_search_text_says_what_to_type():
    assert "Type an activity" in text_of(views.explore_result(AppFakeConn(), "", None, 30, "All", 70))


# ---- Data quality ------------------------------------------------------------------------


def test_the_quality_tab_shows_the_verified_counts():
    text = text_of(views.quality_result(AppFakeConn()))
    for expected in ("35,816", "2,021", "10,153", "17.3%"):
        assert expected in text


def test_the_quality_chart_plots_the_usable_share_not_the_non_null_share():
    fig = figures(views.quality_result(AppFakeConn()))[0]
    assert list(fig.data[0].x) == [76.8, 83.4]  # pct_usable; pct_with_calories would be 79.1, 86.9


def test_the_quality_tab_says_how_many_rows_record_zero_calories():
    assert "1,576 item-years record exactly 0 kcal" in text_of(views.quality_result(AppFakeConn()))


def test_the_quality_tab_names_the_starbucks_limitation():
    text = text_of(views.quality_result(AppFakeConn()))
    assert "Starbucks" in text and "3,849" in text and "655" in text


# ---- charts ------------------------------------------------------------------------------


def test_chart_axes_are_fixed_so_scrolling_never_zooms():
    fig = views.bar_figure(
        pd.DataFrame({"name": ["a", "b"], "n": [3, 5]}), "name", "n", "Minutes", height=100
    )
    assert fig.layout.xaxis.fixedrange is True and fig.layout.yaxis.fixedrange is True


def test_decimal_values_from_the_database_are_plotted():
    from decimal import Decimal

    frame = pd.DataFrame({"name": ["a"], "n": [Decimal("76.8")]})
    fig = views.bar_figure(frame, "name", "n", "x", height=100)
    assert list(fig.data[0].x) == [76.8]


def test_long_labels_are_wrapped_and_give_their_chart_more_height():
    label = "Swimming, crawl, fast speed, ~75 yards/minute, vigorous effort"
    assert "<br>" in views.wrap_label(label)
    assert views.chart_height([label]) > views.chart_height(["Jogging"])


# ---- when the database fails -------------------------------------------------------------


def shown(tree) -> str:
    return text_of(tree)


def test_a_paused_database_never_shows_the_host_or_the_user():
    # error_view takes what the connection raised, so raise it the way a paused project does
    try:
        views.meal_result(DownConn(), "McDonald's", 1, 70)
    except Exception as exc:
        tree = views.error_view("Meal", exc, DownConn())
    text = shown(tree)
    assert FAKE_HOST not in text and FAKE_USER not in text
    assert "not responding" in text


def test_refused_credentials_are_not_reported_as_an_unreachable_database():
    try:
        views.meal_result(BadPasswordConn(), "McDonald's", 1, 70)
    except Exception as exc:
        tree = views.error_view("Meal", exc, BadPasswordConn())
    text = shown(tree)
    assert "refused the username or the password" in text
    assert "not responding" not in text
    assert FAKE_HOST not in text and FAKE_USER not in text


def test_a_cancelled_query_says_so_instead_of_blaming_the_network():
    try:
        views.meal_result(QueryTimeoutConn(), "McDonald's", 1, 70)
    except Exception as exc:
        tree = views.error_view("Meal", exc, QueryTimeoutConn())
    text = shown(tree)
    assert "took too long" in text and "not responding" not in text


def test_a_whole_connection_string_in_the_password_is_recognised_without_showing_it():
    class Engine:
        class url:
            password = "postgresql://dbowner:hunter2pw@realhost.example:5432/postgres"
            username = "dbowner"
            drivername = "postgresql"
            port = 5432

    class Conn:
        engine = Engine()

    exc = RuntimeError("FATAL: password authentication failed")
    text = shown(views.error_view("Meal", exc, Conn()))
    assert "holds a whole connection string" in text
    # the message holds a generic example; the values that were really pasted must not appear
    assert "hunter2pw" not in text and "realhost" not in text and "dbowner" not in text


def test_one_failing_view_does_not_stop_the_others(monkeypatch):
    monkeypatch.setattr(app_dash, "get_conn", lambda: SlowQueryErrorConn())
    broken = app_dash.safe("Compare chains", views.compare_result, "12020", 70)
    fine = app_dash.safe("Data quality", views.quality_result)
    assert "could not be loaded" in shown(broken)
    assert "35,816" in shown(fine)


def test_missing_settings_name_the_fix(monkeypatch):
    from dash_data import SettingsMissing

    def no_settings():
        raise SettingsMissing()

    monkeypatch.setattr(app_dash, "get_conn", no_settings)
    text = shown(app_dash.safe("Meal", views.meal_controls))
    assert "DB_HOST" in text and "five separate values" in text


# ---- the callbacks, through Flask ---------------------------------------------------------


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(app_dash, "get_conn", lambda: AppFakeConn())
    app_dash.app.server.config["TESTING"] = True
    return app_dash.app.server.test_client()


def call(client, output, inputs, state=None):
    """What the browser sends when a component changes, and what comes back."""
    out_id, out_prop = output.split(".")
    body = {
        "output": output,
        "outputs": {"id": out_id, "property": out_prop},
        "inputs": [{"id": i.split(".")[0], "property": i.split(".")[1], "value": v} for i, v in inputs],
        "state": [{"id": s.split(".")[0], "property": s.split(".")[1], "value": v} for s, v in (state or [])],
        "changedPropIds": [inputs[0][0]],
    }
    response = client.post("/_dash-update-component", json=body)
    assert response.status_code == 200, response.get_data(as_text=True)[:300]
    return json.dumps(response.get_json())


def test_the_page_loads(client):
    assert client.get("/").status_code == 200
    layout = client.get("/_dash-layout").get_data(as_text=True)
    assert "Menu to Movement" in layout and "Your weight" in layout


def test_selecting_the_quality_tab_renders_it(client):
    body = call(client, "tab-body.children", [("tabs.active_tab", "quality")])
    assert "35,816" in body


def test_selecting_the_meal_tab_renders_its_controls(client):
    body = call(client, "tab-body.children", [("tabs.active_tab", "meal")])
    assert "meal-restaurant" in body and "meal-item" in body


def test_choosing_a_restaurant_fills_the_item_dropdown(client):
    # two outputs on one callback use Dash's multi-output form
    payload = {
        "output": "..meal-item.options...meal-item.value..",
        "outputs": [{"id": "meal-item", "property": "options"}, {"id": "meal-item", "property": "value"}],
        "inputs": [{"id": "meal-restaurant", "property": "value", "value": "McDonald's"}],
        "changedPropIds": ["meal-restaurant.value"],
    }
    response = client.post("/_dash-update-component", json=payload)
    assert response.status_code == 200
    out = json.dumps(response.get_json())
    assert "Big Mac (540 kcal)" in out


def test_moving_the_weight_slider_updates_the_meal_cards(client):
    body = call(
        client,
        "meal-result.children",
        [("meal-item.value", 1), ("weight.value", 40), ("meal-extra.value", ""), ("meal-activity.value", None)],
        state=[("meal-restaurant.value", "McDonald's")],
    )
    assert "108" in body  # jogging at 40 kg


# ---- the tray ---------------------------------------------------------------------------


def test_a_tray_of_one_big_mac_gives_the_same_minutes_as_the_single_item_view():
    single = cards(views.meal_result(AppFakeConn(), "McDonald's", 1, 70))
    tray = cards(views.tray_result(AppFakeConn(), [1], 70))
    assert tray == single == {"Competitive soccer": "49", "Jogging": "62", "Casual soccer": "66", "Walking": "132"}


def test_two_big_macs_are_priced_as_one_order_of_1080_kcal():
    one = text_of(views.tray_result(AppFakeConn(), [1], 70))
    two = text_of(views.tray_result(AppFakeConn(), [1, 1], 70))
    assert "540 kcal" in one and "1,080 kcal" in two
    assert cards(views.tray_result(AppFakeConn(), [1, 1], 70))["Competitive soccer"] == "97"  # 1,080 kcal, MET 9.5
    assert "Big Mac \u00d7 2" in two


def test_an_empty_tray_shows_nothing():
    assert text_of(views.tray_result(AppFakeConn(), [], 70)) == ""
    assert text_of(views.tray_result(AppFakeConn(), None, 70)) == ""


def test_an_item_that_is_no_longer_in_the_database_is_ignored():
    assert text_of(views.tray_result(AppFakeConn(), [999], 70)) == ""
    mixed = text_of(views.tray_result(AppFakeConn(), [1, 999], 70))
    assert "1 item" in mixed and "540 kcal" in mixed


def test_the_nutrient_panel_says_what_it_could_not_count():
    text = text_of(views.tray_result(AppFakeConn(), [1, 2], 70))
    assert "Sodium" in text and "1,010 mg" in text  # item 2 has no sodium
    assert "44%" in text  # 1,010 of 2,300 mg
    assert "1 of 2" in text  # one item missing sodium; one with impossible protein
    assert "n/a" in text  # sugar has no daily value


def test_walking_distance_comes_from_the_walking_minutes_at_five_km_per_hour():
    text = text_of(views.tray_result(AppFakeConn(), [1], 70))
    # 540 kcal at MET 3.5, 70 kg is 132 minutes of walking: 132 / 60 * 5 = 11.0 km
    assert "11.0 km" in text and "5 km/h" in text


def test_tray_text_is_shown_as_text():
    class Tricky(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            frame = super().query(sql, params, ttl)
            if "= any(:ids)" in " ".join(sql.split()):
                frame["item_name"] = "<b>Big</b> Mac"
            return frame

    assert "<b>Big</b> Mac" in text_of(views.tray_result(Tricky(), [1], 70))


def test_the_activity_picker_lists_groups_and_then_activities():
    controls = text_of(views.activity_group_controls(AppFakeConn()))
    assert "Compare with something you already do" in controls
    options = views.group_activity_options(AppFakeConn(), "bicycling")
    assert [o["value"] for o in options] == ["01010", "01015"]
    assert "MET 14" in options[0]["label"]
    assert views.group_activity_options(AppFakeConn(), None) == []


def test_a_picked_activity_joins_the_cards_and_the_tray():
    plain = views.meal_result(AppFakeConn(), "McDonald's", 1, 70)
    picked = views.meal_result(AppFakeConn(), "McDonald's", 1, 70, "", "01015")
    assert len(cards(picked)) == len(cards(plain)) + 1
    tray = text_of(views.tray_result(AppFakeConn(), [1], 70, "01015"))
    assert "bicycling" in tray.lower()


def test_the_tray_adds_removes_one_copy_and_clears():
    assert app_dash.next_tray([], "add", 7) == [7]
    assert app_dash.next_tray([7], "add", 7) == [7, 7]
    assert app_dash.next_tray([7, 7, 3], 7) == [7, 3]  # one copy only
    assert app_dash.next_tray([7], 99) == [7]  # not in the tray: nothing happens
    assert app_dash.next_tray([7, 3], "clear") == []
    assert app_dash.next_tray([1], "add", None) == [1]  # no item picked yet


def test_the_tray_has_a_size_limit():
    full = list(range(app_dash.MAX_TRAY))
    assert len(app_dash.next_tray(full, "add", 999)) == app_dash.MAX_TRAY


def test_the_page_keeps_the_tray_in_the_session_store(client):
    layout = client.get("/_dash-layout").get_data(as_text=True)
    assert '"id":"tray"' in layout.replace(" ", "") and "session" in layout


def test_the_meal_tab_has_the_order_button_and_the_group_picker(client):
    body = call(client, "tab-body.children", [("tabs.active_tab", "meal")])
    for part in ("add-to-tray", "clear-tray", "tray-result", "meal-group", "meal-activity"):
        assert part in body


def test_the_tray_result_follows_the_store_and_the_weight(client):
    body = call(
        client,
        "tray-result.children",
        [("tray.data", [1, 1]), ("custom-foods.data", []), ("weight.value", 70), ("meal-activity.value", None)],
    )
    assert "1,080 kcal" in body and "Your order" in body


def test_a_very_long_activity_name_is_cut_in_the_list_but_whole_on_hover():
    class Long(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            frame = super().query(sql, params, ttl)
            if "where major_heading = :heading" in " ".join(sql.split()):
                frame["activity_description"] = "ballroom dance, " + "waltz, tango, " * 20
            return frame

    option = views.group_activity_options(Long(), "dancing")[0]
    assert len(option["label"]) < 90 and option["label"].count("...") == 1
    assert option["title"].startswith("ballroom dance, waltz") and len(option["title"]) > 200


# ---- What changed -----------------------------------------------------------------------


def test_what_changed_shows_the_counts_from_the_database():
    text = text_of(views.changed_result(AppFakeConn()))
    for number in ("13,577", "8,553", "2,494", "2,530", "2,105"):
        assert number in text
    assert "94 pairs" in text


def test_the_chain_chart_has_up_and_down_bars_and_a_fixed_signed_axis():
    fig = figures(views.changed_result(AppFakeConn()))[0]
    xs = list(fig.data[0].x)
    assert min(xs) < 0 < max(xs)
    assert len(xs) == 2 * views.CHAINS_SHOWN  # the ten that fell most and the ten that rose most
    assert fig.layout.xaxis.fixedrange and fig.layout.yaxis.fixedrange
    assert fig.layout.xaxis.range[0] < min(xs) and fig.layout.xaxis.range[1] > max(xs)
    colors = list(fig.data[0].marker.color)
    assert colors[0] != colors[-1]  # down and up are told apart
    assert "(30 items)" in " ".join(fig.data[0].y)


def test_a_chain_in_the_middle_is_not_drawn_but_the_extremes_are():
    labels = " ".join(figures(views.changed_result(AppFakeConn()))[0].data[0].y)
    assert "Chain 00" in labels and "Chain 24" in labels and "Chain 12" not in labels


def test_the_tables_show_both_years_and_the_removed_pairs_are_listed_openly():
    text = text_of(views.changed_result(AppFakeConn()))
    assert "2017 kcal" in text and "2018 kcal" in text and "Change (kcal)" in text
    assert "Famous Dave's" in text and "-1,175" in text
    assert "3 Meat Treat Pizza" in text and "Oreo Blizzard Cake" in text  # inside the details


def test_the_four_judgement_calls_are_written_on_the_page():
    text = text_of(views.changed_result(AppFakeConn()))
    assert "at least 3 times" in text and "at least 50 kcal" in text
    assert "20 comparable items" in text and "Starbucks" in text


def test_what_changed_says_so_when_no_item_has_both_years():
    class Nothing(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            if "filter (where delta = 0)" in " ".join(sql.split()):
                return pd.DataFrame([{"pairs": 0, "unchanged": 0, "up": 0, "down": 0,
                                      "moved": 0, "size_changes": 0, "moved_kept": 0}])
            return super().query(sql, params, ttl)

    assert "nothing to compare" in text_of(views.changed_result(Nothing()))


def test_what_changed_copes_with_no_chain_reaching_the_minimum():
    class NoChains(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            if "group by restaurant_name" in " ".join(sql.split()) and "with pairs as" in sql:
                return pd.DataFrame(columns=["restaurant_name", "items", "avg_delta"])
            return super().query(sql, params, ttl)

    text = text_of(views.changed_result(NoChains()))
    assert "No chain has 20 or more comparable items" in text and "13,577" in text


def test_what_changed_text_from_the_database_is_shown_as_text():
    class Tricky(AppFakeConn):
        def query(self, sql, params=None, ttl=None):
            frame = super().query(sql, params, ttl)
            if "item_name" in frame.columns and "kcal_2017" in frame.columns:
                frame["item_name"] = "<script>x</script>"
            return frame

    assert "<script>x</script>" in text_of(views.changed_result(Tricky()))


def test_the_what_changed_tab_exists_and_renders_through_the_app(client):
    assert ("changed", "What changed") in views.TABS
    body = call(client, "tab-body.children", [("tabs.active_tab", "changed")])
    assert "13,577" in body and "Four judgement calls" in body


# ---- design critique fixes ----------------------------------------------------------------


def test_the_hero_leads_with_the_item_and_has_no_small_label_above_it():
    hero = views.hero("Big Mac", 540, "McDonald's")
    # the food icon is decoration (aria-hidden), not a text label, so it is left out here
    children = [c for c in hero.children if getattr(c, "className", "") != "m2m-food-badge"]
    assert children[0].className == "m2m-hero-title" and text_of(children[0]) == "Big Mac"
    assert "McDonald's" in text_of(children[1]) and "540 kcal" in text_of(children[1])


def test_a_chart_reserves_its_height_before_the_plot_library_arrives():
    box = views.chart(views.bar_figure(pd.DataFrame({"a": ["x"], "b": [1]}), "a", "b", "t", height=240), 240)
    assert box.style["minHeight"] == "240px"
    assert isinstance(box.children, dcc.Graph) and box.children.style["height"] == "240px"


def test_explore_shows_the_budget_as_a_readout_not_a_tooltip_over_its_label():
    controls = views.explore_controls(AppFakeConn())
    ids = {getattr(n, "id", None) for n in walk(controls)}
    assert "explore-minutes-readout" in ids
    sliders = [n for n in walk(controls) if getattr(n, "id", None) == "explore-minutes"]
    assert sliders and getattr(sliders[0], "tooltip", None) is None


def test_one_section_adds_activities_to_the_chart():
    meal = views.meal_controls(AppFakeConn())
    extras = [n for n in walk(meal) if getattr(n, "id", None) == "meal-extra"]
    assert len(extras) == 1  # the word search lives beside the group and activity pickers
    assert "Or search by word" in text_of(views.activity_group_controls(AppFakeConn()))


def test_the_formula_in_the_header_explains_met_on_hover():
    layout = app_dash.page()
    formulas = [n for n in walk(layout) if getattr(n, "className", None) == "m2m-formula"]
    assert formulas and "MET" in formulas[0].title and "sitting still" in formulas[0].title


def test_the_secondary_text_colour_is_dark_enough_on_the_page_and_the_hero():
    def luminance(hex_colour):
        r, g, b = (int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        f = lambda v: v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)

    def ratio(a, b):
        la, lb = sorted((luminance(a), luminance(b)), reverse=True)
        return (la + 0.05) / (lb + 0.05)

    for background in ("#FDFBF7", "#FFFFFF", "#FFF1E8"):
        assert ratio(views.MUTED, background) >= 4.5
    css = (Path(__file__).resolve().parent.parent / "assets" / "style.css").read_text()
    assert f"--muted: {views.MUTED}" in css  # the chart colour and the page colour are one value


# ---- your own food ------------------------------------------------------------------------

MONSTER = {"id": -1, "name": "Monster", "calories": 210, "sodium": 370, "total_fat": 0, "dietary_fiber": 0, "protein": 0}


def test_your_own_food_counts_in_the_tray_like_a_menu_item():
    tray = views.tray_result(AppFakeConn(), [-1], 70, None, [MONSTER])
    text = text_of(tray)
    assert "Monster" in text and "210 kcal" in text and "Your own food" in text
    assert cards(tray)["Jogging"] == "24"  # 210 kcal / (7.5 x 70) x 60
    assert "370 mg" in text  # the sodium typed in is summed


def test_your_own_food_and_a_menu_item_add_up():
    text = text_of(views.tray_result(AppFakeConn(), [1, -1], 70, None, [MONSTER]))
    assert "750 kcal" in text and "2 items" in text


def test_a_nutrient_left_blank_is_not_counted_as_zero():
    plain = dict(MONSTER, sodium=None, total_fat=None, dietary_fiber=None, protein=None)
    text = text_of(views.tray_result(AppFakeConn(), [-1], 70, None, [plain]))
    assert "1 of 1" in text  # the last column says it was left out


def test_an_own_food_that_was_removed_from_the_store_is_skipped():
    assert text_of(views.tray_result(AppFakeConn(), [-5], 70, None, [MONSTER])) == ""


def test_adding_your_own_food_checks_what_was_typed():
    foods, new_id, problem = app_dash.add_custom_food([], "Monster", 210, 370, 0, 0, 0)
    assert problem is None and new_id == -1 and foods[0]["name"] == "Monster" and foods[0]["calories"] == 210
    foods, new_id, _ = app_dash.add_custom_food(foods, "Water", 5, None, None, None, None)
    assert new_id == -2 and len(foods) == 2
    for bad_calories in (None, 0, -5, 99999):
        _, new_id, problem = app_dash.add_custom_food([], "x", bad_calories, None, None, None, None)
        assert new_id is None and "calories" in problem.lower()
    _, new_id, problem = app_dash.add_custom_food([], "x", 100, -3, None, None, None)
    assert new_id is None and "negative" in problem.lower()


def test_an_own_food_without_a_name_gets_a_plain_one_and_long_names_are_cut():
    foods, _, _ = app_dash.add_custom_food([], "  ", 100, None, None, None, None)
    assert foods[0]["name"] == "My food"
    foods, _, _ = app_dash.add_custom_food([], "x" * 200, 100, None, None, None, None)
    assert len(foods[0]["name"]) <= 60


def test_the_tray_can_remove_an_own_food():
    assert app_dash.next_tray([-1, 4], -1) == [4]


# ---- saving an own food for review ---------------------------------------------------------


def test_a_shared_food_is_sent_as_pending_with_bound_values_and_a_cap():
    conn = AppFakeConn()
    conn.writes.clear()
    assert q.save_user_food(conn, {"name": "Monster'); drop table x;--", "calories": 210, "sodium": 370}) == "saved"
    sql, params = conn.writes[0]
    assert "insert into user_food" in sql and ":name" in sql and "drop table" not in sql
    assert params["name"].startswith("Monster") and params["cap"] == q.SAVED_PER_HOUR
    assert "status" not in sql  # the table default is 'pending'; the app cannot approve its own rows


def test_the_same_food_twice_is_not_saved_again():
    conn = AppFakeConn()
    conn.writes.clear()
    conn.duplicate = True
    assert q.save_user_food(conn, {"name": "monster", "calories": 210}) == "duplicate"
    assert conn.writes == []


def test_an_insert_that_returns_nothing_means_the_hourly_cap_was_reached():
    conn = AppFakeConn()
    conn.write_answer = []
    assert q.save_user_food(conn, {"name": "x", "calories": 5}) == "busy"


def test_only_approved_foods_are_listed_and_a_pending_one_cannot_be_fetched_by_id():
    assert "status = 'approved'" in " ".join(inspect.getsource(q.list_saved_foods).split())
    assert "status = 'approved'" in " ".join(inspect.getsource(q.saved_food).split())


def test_the_saved_foods_picker_lists_approved_foods_with_their_calories():
    form = text_of(views.own_food_form(AppFakeConn()))
    assert "Monster Energy (210 kcal)" in form or any(
        o["label"] == "Monster Energy (210 kcal)" for n in walk(views.own_food_form(AppFakeConn()))
        for o in (getattr(n, "options", None) or []) if isinstance(o, dict)
    )


def test_the_form_still_draws_when_the_saved_list_cannot_be_read():
    form = views.own_food_form(DownConn())
    assert "add-custom" in {getattr(n, "id", None) for n in walk(form)}


def test_sharing_reports_what_happened_and_never_shows_a_database_error(monkeypatch):
    conn = AppFakeConn()
    monkeypatch.setattr(app_dash, "get_conn", lambda: conn)
    food = {"name": "Monster", "calories": 210}
    assert "Sent for review" in app_dash.share_food(food)
    conn.duplicate = True
    assert "already shared" in app_dash.share_food(food)
    conn.duplicate = False
    conn.write_answer = []
    assert "Too many" in app_dash.share_food(food)

    monkeypatch.setattr(app_dash, "get_conn", lambda: DownConn())
    message = app_dash.share_food(food)
    assert "still in your order" in message and FAKE_HOST not in message and FAKE_USER not in message


def test_adding_a_saved_food_puts_it_in_the_order_as_an_own_food(monkeypatch):
    monkeypatch.setattr(app_dash, "get_conn", lambda: AppFakeConn())
    tray, foods, message = app_dash.add_saved_food([1], [], 7)
    assert tray == [1, -1] and foods[0]["name"] == "Monster Energy" and foods[0]["calories"] == 210
    assert "Added Monster Energy" in message
    # a food with blanks keeps them blank
    _, foods, _ = app_dash.add_saved_food([], [], 9)
    assert foods[0]["sodium"] is None and foods[0]["total_fat"] == 8
    assert app_dash.add_saved_food([], [], None)[2] == "Choose a saved food first."


def test_a_saved_food_that_is_gone_or_unreadable_says_so(monkeypatch):
    monkeypatch.setattr(app_dash, "get_conn", lambda: AppFakeConn())
    assert "no longer" in app_dash.add_saved_food([], [], 12345)[2]
    monkeypatch.setattr(app_dash, "get_conn", lambda: DownConn())
    assert "could not be read" in app_dash.add_saved_food([], [], 7)[2]


# ---- the order: an overview, then one panel per meal --------------------------------------


def classes(tree, name):
    return [n for n in walk(tree) if name in (getattr(n, "className", None) or "").split()]


def test_an_order_has_one_overview_and_one_panel_per_meal():
    tray = views.tray_result(AppFakeConn(), [1, 2], 70)
    assert len(classes(tray, "m2m-overview")) == 1
    meals = classes(tray, "m2m-meal")
    assert len(meals) == 2
    assert "Meal by meal" in text_of(tray) and "Whole order" in text_of(tray)


def test_each_meal_panel_has_its_own_minutes_kcal_and_share_of_the_order():
    meals = classes(views.tray_result(AppFakeConn(), [1, 2], 70), "m2m-meal")
    first, second = (text_of(m) for m in meals)
    assert "540 kcal" in first and "62" in first and "49%" in first  # jogging: 540 / (7.5 x 70) x 60
    assert "560 kcal" in second and "64" in second and "51%" in second
    assert "n/a" in second  # item 2 has no sodium: shown as missing, not zero


def test_the_overview_adds_the_meals_together():
    tray = views.tray_result(AppFakeConn(), [1, 2], 70)
    assert cards(tray)["Jogging"] == "126"  # 1,100 kcal, MET 7.5
    assert len(cards(tray)) == 4  # the panels per meal do not add result cards of their own
    assert "2 items" in text_of(classes(tray, "m2m-overview")[0]) and "1,100 kcal" in text_of(classes(tray, "m2m-overview")[0])


def test_the_same_dish_twice_is_one_panel_that_says_so():
    tray = views.tray_result(AppFakeConn(), [1, 1], 70)
    meals = classes(tray, "m2m-meal")
    assert len(meals) == 1
    text = text_of(meals[0])
    assert "Big Mac × 2" in text and "1,080 kcal" in text and "100%" in text


def test_every_meal_panel_has_a_remove_button_with_its_id():
    ids = {n.id["index"] for n in walk(views.tray_result(AppFakeConn(), [1, 2], 70))
           if isinstance(getattr(n, "id", None), dict) and n.id.get("type") == "tray-remove"}
    assert ids == {1, 2}


def test_an_own_food_has_a_panel_too():
    meals = classes(views.tray_result(AppFakeConn(), [1, -1], 70, None, [MONSTER]), "m2m-meal")
    assert len(meals) == 2 and "Your own food" in text_of(meals[1]) and "210 kcal" in text_of(meals[1])


def test_intensity_uses_the_standard_met_cut_offs():
    assert [views.intensity(m) for m in (2.9, 3, 5.9, 6, 9.5)] == ["Light", "Moderate", "Moderate", "Vigorous", "Vigorous"]
    text = text_of(views.meal_result(AppFakeConn(), "McDonald's", 1, 70))
    assert "Vigorous" in text and "Moderate" in text  # jogging 7.5 and walking 3.5


def test_the_met_guide_lists_the_live_activities_by_level():
    text = text_of(views.meal_result(AppFakeConn(), "McDonald's", 1, 70))
    assert "What is MET?" in text and "Walking (3.5)" in text and "Jogging (7.5)" in text
    assert "None of the four shown here" in text  # nothing light among the four


def test_duration_text_and_activity_icons():
    import dash_views as v

    assert v.duration_text(45) == "45 min"
    assert v.duration_text(139) == "2 h 19 min"
    assert v.duration_text(120) == "2 h"
    assert v.activity_icon("12020") == "\U0001F3C3"
    assert v.activity_icon("99999", "Bicycling") == "\U0001F6B4"
    assert v.activity_icon("99999", "Unknown") == "•"


def test_compare_highlights_the_meal_tab_chain_and_labels_hours():
    tree = views.compare_result(AppFakeConn(), "12020", 70, False, "Zaxby's")
    bar = figures(tree)[0].data[0]
    colors = dict(zip(bar.y, bar.marker.color))
    assert colors["Zaxby's"] == views.HIGHLIGHT and colors["Hooters"] == views.MOVE
    assert all(" min" in t or t.endswith(" h") for t in bar.text)
    assert "picked in the Meal tab" in text_of(tree)


def test_explore_shows_one_card_per_chain_when_no_restaurant_is_chosen():
    tree = views.explore_result(AppFakeConn(), "jogging", "12020", 30, "All", 70, "Burgers")
    text = text_of(tree)
    assert "One idea from each chain" in text
    assert "Hamburger" in text and "Chicken Wrap" in text


def test_weight_readout_also_shows_pounds():
    import app_dash

    text = text_of(app_dash.show_weight(70))
    assert "70" in text and "kg" in text and "154 lb" in text


def test_food_icon_reads_the_name_first_then_the_category():
    assert views.food_icon("Big Mac") == "\U0001F354"
    assert views.food_icon("Large French Fries") == "\U0001F35F"
    assert views.food_icon("Mystery Plate", "Salads") == "\U0001F957"
    assert views.food_icon("Mystery Plate") == "\U0001F37D️"


# ---- extras merged from visual-refresh --------------------------------------------------------


def test_short_food_words_must_start_a_word():
    assert views.food_icon("Ribeye Steak") == "\U0001F969"  # "tea" is inside "steak": not a drink
    assert views.food_icon("Sweet Tea, Large") == "\U0001F964"
    assert views.food_icon("10 pc Chicken McNuggets") == "\U0001F357"
    assert views.food_icon("Caramel Latte, Grande") == "☕"
    assert views.food_icon("Mocha Frappuccino") == "☕"  # coffee is checked before drinks
    assert views.food_icon("Baconator") == "\U0001F354"


def test_the_extra_motion_stops_for_reduced_motion():
    assets = Path(__file__).resolve().parent.parent / "assets"
    script = (assets / "motion.js").read_text()
    assert "prefers-reduced-motion" in script and "m2m-big-number" in script
    css = (assets / "style.css").read_text()
    assert "m2m-bob" in css and css.count("prefers-reduced-motion") >= 3


# ---- round 3: race track, receipt, empty states, stat icons, footer ----------------------------


def lanes(tree):
    return [n for n in walk(tree) if "m2m-lane" in (getattr(n, "className", None) or "").split()]


def test_the_track_ends_at_the_next_30_minute_mark():
    assert views.track_end(0) == 30
    assert views.track_end(30) == 30
    assert views.track_end(31) == 60
    assert views.track_end(132) == 150
    assert views.track_end(231) == 240 and views.track_step(231) == 60  # hourly ticks on a long track
    assert views.track_end(151) == 180


def test_the_race_track_places_each_runner_at_its_minutes():
    shown = pd.DataFrame({
        "activity_code": ["12020", "17160"], "activity": ["Jogging", "Walking"],
        "minutes_exact": [62.0, 132.0], "met_value": [7.5, 3.5],
    })
    track = views.race_track(shown, "12020")
    found = lanes(track)
    assert len(found) == 2 and "m2m-lane-lead" in found[0].className
    runners = [n for n in walk(track) if getattr(n, "className", None) == "m2m-runner"]
    assert [r.style["left"] for r in runners] == ["41.33%", "88.00%"]  # 62/150 and 132/150
    assert "62 min" in text_of(track) and "132 min" in text_of(track)
    ticks = [text_of(n) for n in walk(track) if getattr(n, "className", None) == "m2m-tick"]
    assert ticks == ["0", "30", "60", "90", "120", "150"]


def test_the_meal_tab_has_a_race_track_beside_the_item_and_the_same_numbers():
    tree = views.meal_result(AppFakeConn(), "McDonald's", 1, 70)
    classes = [getattr(n, "className", None) for n in walk(tree)]
    assert "m2m-split-left" in classes and "m2m-split-right" in classes and "m2m-track" in classes
    assert len(lanes(tree)) == 4
    assert cards(tree)["Jogging"] == "62"  # the cards are unchanged


def test_the_order_reads_like_a_receipt():
    tray = views.tray_result(AppFakeConn(), [1, 1], 70)
    receipts = [n for n in walk(tray) if "m2m-receipt" in (getattr(n, "className", None) or "").split()]
    assert receipts
    lines = [text_of(n) for n in walk(tray) if getattr(n, "className", None) == "m2m-receipt-line"]
    assert len(lines) == 1 and "× 2" in lines[0] and "1,080 kcal" in lines[0]
    assert "Total" in text_of(receipts[0]) and "Same energy as" in text_of(receipts[0])
    assert "Pay it off" not in text_of(tray)  # neutral wording, no burn-it-off language


def test_an_empty_result_is_friendly_and_keeps_its_message():
    empty = views.empty_state("No menu item fits this budget.")
    assert empty.role == "status" and "No menu item fits this budget." in text_of(empty)
    icons = [n for n in walk(empty) if getattr(n, "className", None) == "m2m-empty-icon"]
    assert icons and getattr(icons[0], "aria-hidden") == "true"


def test_data_quality_cards_have_an_icon_and_a_tone():
    tree = views.quality_result(AppFakeConn())
    tones = [n.className for n in walk(tree) if "m2m-stat " in (getattr(n, "className", None) or "")]
    assert len(tones) == 4 and any("m2m-tone-stop" in t for t in tones)
    plain = views.stat_card("Meals", "1")
    assert plain.className == "m2m-card"  # without a tone the card is as before


def test_the_footer_names_the_sources_and_the_team():
    text = text_of(app_dash.footer())
    for part in ("MenuStat", "Compendium", "19–59", "IDC 5130"):
        assert part in text
    assert "Prepared by Gustavo Penna, Bruno Valdez, Sebastian Pedraza, Juan Maya" in text


def test_dark_mode_and_reduced_motion_are_in_the_stylesheet():
    css = (Path(__file__).resolve().parent.parent / "assets" / "style.css").read_text()
    assert "prefers-color-scheme: dark" in css
    assert ".m2m-runner, .m2m-lane-trail { transition: none; }" in css


# ---- cleanup pass ---------------------------------------------------------------------------


def test_a_heading_can_carry_a_decorative_icon():
    plain = views.heading("Rejected rows by reason")
    assert plain.children == "Rejected rows by reason"
    fancy = views.heading("Rejected rows by reason", "\U0001F6AB")
    assert text_of(fancy).endswith("Rejected rows by reason")
    assert getattr(fancy.children[0], "aria-hidden") == "true"


def test_the_picked_chain_is_orange_so_it_shows_in_light_and_dark_mode():
    assert views.HIGHLIGHT == views.ACCENT


def test_the_page_uses_the_burger_favicon_and_its_title():
    assert "favicon.svg" in app_dash.app.index_string and "{%favicon%}" not in app_dash.app.index_string
    assert (Path(__file__).resolve().parent.parent / "assets" / "favicon.svg").exists()
    assert app_dash.app.title == "Menu to Movement"


def test_explore_uses_neutral_wording():
    text = text_of(views.explore_result(AppFakeConn(), "jogging", "12020", 30, "All", 70))
    assert "burn" not in text.lower()
