"""Menu to Movement, the Dash version: how many minutes of exercise does a meal cost?

Layout and wiring only. What each tab shows is in dash_views.py, SQL is in queries.py, the
formulas are in calc.py, the connection is in dash_data.py.

Run it locally:   python app_dash.py
Run it hosted:    gunicorn app_dash:server
"""

from __future__ import annotations

import logging

import dash_bootstrap_components as dbc
from dash import ALL, Dash, Input, Output, State, callback, ctx, dcc, html, no_update
from dash.exceptions import PreventUpdate

import dash_views as views
import pandas as pd
import queries as q
from dash_data import get_conn

log = logging.getLogger(__name__)

FONT = (
    "https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700"
    "&family=Instrument+Serif&display=swap"
)

# A small icon in front of each tab name (decoration; the tab ids and names stay the same)
TAB_ICONS = {"meal": "\U0001F354", "compare": "\U0001F4CA", "explore": "\U0001F50E",
             "changed": "\U0001F504", "quality": "\u2705"}

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, FONT],
    suppress_callback_exceptions=True,  # the controls of a tab exist only while it is open
    title="Menu to Movement",
    update_title=None,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server  # what gunicorn serves

# The tab icon: a small burger drawn in SVG (assets/favicon.svg), in place of Dash's default.
app.index_string = app.index_string.replace(
    "{%favicon%}", '<link rel="icon" type="image/svg+xml" href="/assets/favicon.svg">'
)


MAX_TRAY = 30  # a whole order, not a catalogue: keeps one query and one page small


def next_tray(tray, action, item_id=None) -> list:
    """The tray after one click. `action` is "add", "clear" or the id of the item to remove
    (one copy of it: two Big Macs and a click on Remove leaves one)."""
    tray = [int(i) for i in (tray or [])]
    if action == "add":
        if item_id is not None and len(tray) < MAX_TRAY:
            tray.append(int(item_id))
    elif action == "clear":
        tray = []
    elif action in tray:
        tray.remove(action)
    return tray


MAX_CALORIES = 5000  # one item; a typo like 21000 is refused instead of drawn
NAME_LENGTH = 60


def add_custom_food(foods, name, calories, sodium, total_fat, dietary_fiber, protein):
    """Add one food the reader typed in. Returns (foods, new_id, problem): `problem` is a
    sentence for the reader and `new_id` is None when nothing was added. Blank nutrients stay
    None (never zero). Own foods get negative ids, so they cannot clash with menu items."""
    foods = list(foods or [])
    try:
        calories = float(calories)
    except (TypeError, ValueError):
        return foods, None, "Calories are required: type the number from the label."
    if not 0 < calories <= MAX_CALORIES:
        return foods, None, f"Calories must be more than 0 and at most {MAX_CALORIES:,}."
    nutrients = {}
    for key, value in (("sodium", sodium), ("total_fat", total_fat), ("dietary_fiber", dietary_fiber), ("protein", protein)):
        if value is None or value == "":
            nutrients[key] = None
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            return foods, None, f"{key.replace('_', ' ').capitalize()} must be a number."
        if number < 0:
            return foods, None, f"{key.replace('_', ' ').capitalize()} cannot be negative."
        nutrients[key] = number
    new_id = min([int(f["id"]) for f in foods] + [0]) - 1
    label = (name or "").strip()[:NAME_LENGTH] or "My food"
    foods.append({"id": new_id, "name": label, "calories": calories, "sugar": None, **nutrients})
    return foods, new_id, None


SHARE_MESSAGES = {
    "saved": "Sent for review: it shows in the shared list once the owner approves it.",
    "duplicate": "Someone already shared this food, so it was not sent again.",
    "busy": "Too many foods were shared this hour, so this one was not sent. It is still in your order.",
}


def share_food(food) -> str:
    """Send one typed-in food for review. Never raises, and never shows the database's error:
    the food is already in the reader's order either way."""
    try:
        return SHARE_MESSAGES[q.save_user_food(get_conn(), food)]
    except Exception:
        log.exception("could not save a shared food")
        return "It could not be shared right now, but it is still in your order."


def add_saved_food(tray, foods, saved_id):
    """Put an approved shared food in the order, as one of the reader's own foods."""
    if saved_id is None:
        return no_update, no_update, "Choose a saved food first."
    if len(tray or []) >= MAX_TRAY:
        return no_update, no_update, f"Your order is full ({MAX_TRAY} items). Remove one first."
    try:
        row = q.saved_food(get_conn(), saved_id)
    except Exception:
        log.exception("could not read a shared food")
        return no_update, no_update, "The shared foods could not be read right now."
    if row.empty:
        return no_update, no_update, "That food is no longer in the shared list."
    r = row.iloc[0]

    def value(name):
        return None if pd.isna(r[name]) else float(r[name])

    foods, new_id, problem = add_custom_food(
        foods, r["food_name"], r["calories"], value("sodium"), value("total_fat"), value("dietary_fiber"), value("protein")
    )
    if new_id is None:
        return no_update, no_update, problem
    return next_tray(tray, "add", new_id), foods, f"Added {foods[-1]['name']} to your order."


def safe(label: str, build, *args):
    """Run one view. The reader gets a message, never a traceback, and one failing tab does
    not take the others down: this is the Dash side of `app.guarded` in the Streamlit app."""
    try:
        conn = get_conn()
    except Exception as exc:  # no settings at all, or a driver that is not installed
        return views.error_view(label, exc)
    try:
        return build(conn, *args)
    except Exception as exc:
        return views.error_view(label, exc, conn)


def page() -> html.Div:
    """The whole page. Built per visit, so reloading it is also the way to try again after a
    refused password: the connection forgets the refusal here."""
    try:
        get_conn().reset()
    except Exception:  # settings missing: the first tab will say so
        pass

    return html.Div(
        className="m2m-shell",
        children=[
            dcc.Store(id="tray", storage_type="session", data=[]),
            dcc.Store(id="picked-chain", storage_type="session", data=views.DEFAULT_RESTAURANT),
            dcc.Store(id="custom-foods", storage_type="session", data=[]),
            html.Header(
                className="m2m-header",
                children=[
                    html.Div(
                        [
                            html.Div(
                                [html.Span("\U0001F354", className="m2m-motif-food"),
                                 html.Span(className="m2m-motif-track"),
                                 html.Span("\U0001F3C3", className="m2m-motif-run")],
                                className="m2m-motif", **{"aria-hidden": "true"},
                            ),
                            html.H1("Menu to Movement", className="m2m-title"),
                            html.P("What does a restaurant meal cost in exercise?", className="m2m-sub"),
                        ]
                    ),
                    html.Code(
                        "minutes = kcal / (MET × weight in kg) × 60",
                        className="m2m-formula",
                        title="MET: how many times more energy an activity burns than sitting still (jogging is about 7.5).",
                    ),
                ],
            ),
            html.Div(
                className="m2m-layout",
                children=[
                    html.Aside(
                        className="m2m-bezel m2m-side",
                        children=html.Div(
                            className="m2m-core",
                            children=[
                                html.Div(
                                    [
                                        html.Label("Your weight", htmlFor="weight", className="m2m-field-label"),
                                        html.Div(id="weight-readout", className="m2m-readout"),
                                    ],
                                    className="m2m-side-head",
                                ),
                                html.Div(
                                    [
                                        dcc.Slider(
                                            id="weight",
                                            min=40,
                                            max=150,
                                            step=1,
                                            value=views.DEFAULT_WEIGHT,
                                            marks={40: "40", 70: "70", 100: "100", 150: "150"},
                                            updatemode="mouseup",
                                        ),
                                        html.P("Every tab uses this weight.", className="m2m-caption"),
                                    ],
                                    className="m2m-side-body",
                                ),
                            ],
                        ),
                    ),
                    html.Main(
                        className="m2m-bezel m2m-main",
                        children=html.Div(
                            className="m2m-core",
                            children=[
                                dbc.Tabs(
                                    id="tabs",
                                    active_tab="meal",
                                    children=[dbc.Tab(label=f"{TAB_ICONS.get(tab_id, '')} {label}".strip(), tab_id=tab_id)
                                              for tab_id, label in views.TABS],
                                ),
                                html.Div(id="tab-body", className="m2m-body"),
                            ],
                        ),
                    ),
                ],
            ),
            footer(),
        ],
    )


TEAM = ("Gustavo Penna", "Bruno Valdez", "Sebastian Pedraza", "Juan Maya")


def footer() -> html.Footer:
    """Sources, the main assumption and who made it. Static text: no number from the data."""
    return html.Footer(
        [
            html.Div(
                [
                    html.Div("Data", className="m2m-foot-title"),
                    html.P("NYC DOHMH MenuStat, restaurant menus from 2017–2018"),
                    html.P("2024 Adult Compendium of Physical Activities (MET values)"),
                ],
                className="m2m-foot-col",
            ),
            html.Div(
                [
                    html.Div("Read with care", className="m2m-foot-title"),
                    html.P("Gross estimate, for adults 19–59. Resting energy is not subtracted."),
                ],
                className="m2m-foot-col",
            ),
            html.Div(
                [
                    html.Div("Team", className="m2m-foot-title"),
                    html.P("Prepared by " + ", ".join(TEAM)),
                    html.P("IDC 5130 Databases for Data Science · New College of Florida · Fall 2026"),
                ],
                className="m2m-foot-col",
            ),
        ],
        className="m2m-footer",
    )


app.layout = page  # a function: Dash calls it on every page load


# ---- the page ---------------------------------------------------------------------------


@callback(Output("weight-readout", "children"), Input("weight", "value"))
def show_weight(weight):
    kg = int(weight or views.DEFAULT_WEIGHT)
    # pounds shown beside kilograms for US readers; the formula always uses kg
    return [html.Span(f"{kg}", className="m2m-readout-number"), " kg",
            html.Span(f" \u00b7 {round(kg * 2.20462)} lb", className="m2m-readout-alt")]


@callback(Output("explore-minutes-readout", "children"), Input("explore-minutes", "value"))
def show_explore_minutes(minutes):
    return [html.Span(f"{int(minutes or 30)}", className="m2m-readout-number"), " min"]


@callback(Output("tab-body", "children"), Input("tabs", "active_tab"))
def show_tab(tab):
    if tab == "compare":
        return safe("Compare chains", views.compare_controls)
    if tab == "explore":
        return safe("Explore", views.explore_controls)
    if tab == "changed":
        return safe("What changed", views.changed_result)
    if tab == "quality":
        return safe("Data quality", views.quality_result)
    return safe("Meal", views.meal_controls)


# ---- Meal -------------------------------------------------------------------------------


@callback(
    Output("meal-item", "options"),
    Output("meal-item", "value"),
    Input("meal-restaurant", "value"),
)
def meal_items(restaurant):
    if not restaurant:
        return [], None
    try:
        return views.meal_item_options(get_conn(), restaurant)
    except Exception:
        # the result next to it asks the database again and says what went wrong
        log.exception("could not list the menu items")
        return [], None


@callback(
    Output("meal-result", "children"),
    Input("meal-item", "value"),
    Input("weight", "value"),
    Input("meal-extra", "value"),
    Input("meal-activity", "value"),
    State("meal-restaurant", "value"),
)
def meal_result(item_id, weight, extra, picked, restaurant):
    return safe("Meal", views.meal_result, restaurant, item_id, weight or views.DEFAULT_WEIGHT, extra or "", picked)


@callback(
    Output("tray", "data"),
    Output("custom-foods", "data"),
    Output("custom-message", "children"),
    Input("add-to-tray", "n_clicks"),
    Input("clear-tray", "n_clicks"),
    Input("add-custom", "n_clicks"),
    Input("add-saved", "n_clicks"),
    Input({"type": "tray-remove", "index": ALL}, "n_clicks"),
    State("meal-item", "value"),
    State("tray", "data"),
    State("custom-foods", "data"),
    State("custom-name", "value"),
    State("custom-calories", "value"),
    State("custom-sodium", "value"),
    State("custom-fat", "value"),
    State("custom-fiber", "value"),
    State("custom-protein", "value"),
    State("custom-share", "value"),
    State("saved-food", "value"),
    prevent_initial_call=True,
)
def change_tray(add, clear, add_own, add_saved, removes, item_id, tray, foods, name, calories, sodium, fat, fiber,
                protein, share, saved_id):
    # A button that was only just drawn reports no clicks: that is not a click.
    if not ctx.triggered or not ctx.triggered[0]["value"]:
        raise PreventUpdate
    trigger = ctx.triggered_id
    if trigger == "add-to-tray":
        return next_tray(tray, "add", item_id), no_update, no_update
    if trigger == "clear-tray":
        return next_tray(tray, "clear"), [], ""
    if trigger == "add-custom":
        foods, new_id, problem = add_custom_food(foods, name, calories, sodium, fat, fiber, protein)
        if new_id is None:
            return no_update, no_update, problem
        if len(tray or []) >= MAX_TRAY:
            return no_update, no_update, f"Your order is full ({MAX_TRAY} items). Remove one first."
        message = f"Added {foods[-1]['name']} to your order."
        if share:
            message += " " + share_food(foods[-1])
        return next_tray(tray, "add", new_id), foods, message
    if trigger == "add-saved":
        return add_saved_food(tray, foods, saved_id)
    return next_tray(tray, trigger["index"]), no_update, no_update


@callback(
    Output("tray-result", "children"),
    Input("tray", "data"),
    Input("custom-foods", "data"),
    Input("weight", "value"),
    Input("meal-activity", "value"),
)
def tray_result(tray, foods, weight, picked):
    return safe("Your order", views.tray_result, tray or [], weight or views.DEFAULT_WEIGHT, picked, foods or [])


@callback(
    Output("meal-activity", "options"),
    Output("meal-activity", "value"),
    Input("meal-group", "value"),
)
def group_activities(heading):
    try:
        return views.group_activity_options(get_conn(), heading), None
    except Exception:
        log.exception("could not list the activities of a group")
        return [], None


# ---- Compare chains ---------------------------------------------------------------------


@callback(Output("picked-chain", "data"), Input("meal-restaurant", "value"), prevent_initial_call=True)
def remember_chain(restaurant):
    """The Compare tab highlights the chain last picked in the Meal tab."""
    return restaurant or no_update


@callback(
    Output("compare-result", "children"),
    Input("compare-activity", "value"),
    Input("weight", "value"),
    Input("compare-all", "value"),
    State("picked-chain", "data"),
)
def compare_result(code, weight, show_all, chain):
    return safe("Compare chains", views.compare_result, code, weight or views.DEFAULT_WEIGHT,
                bool(show_all), chain)


# ---- Explore ----------------------------------------------------------------------------


@callback(
    Output("explore-code", "options"),
    Output("explore-code", "value"),
    Input("explore-term", "value"),
)
def explore_activities(term):
    try:
        return views.explore_activity_options(get_conn(), term or "")
    except Exception:
        log.exception("could not search the activities")
        return [], None


@callback(
    Output("explore-result", "children"),
    Input("explore-code", "value"),
    Input("explore-minutes", "value"),
    Input("explore-restaurant", "value"),
    Input("weight", "value"),
    Input("explore-category", "value"),
    State("explore-term", "value"),
)
def explore_result(code, minutes, restaurant, weight, category, term):
    return safe(
        "Explore",
        views.explore_result,
        term or "",
        code,
        minutes or 30,
        restaurant or "All",
        weight or views.DEFAULT_WEIGHT,
        category or "All",
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8050, debug=False)
