"""Menu to Movement, the Dash version: how many minutes of exercise does a meal cost?

Layout and wiring only. What each tab shows is in dash_views.py, SQL is in queries.py, the
formulas are in calc.py, the connection is in dash_data.py.

Run it locally:   python app_dash.py
Run it hosted:    gunicorn app_dash:server
"""

from __future__ import annotations

import logging

import dash_bootstrap_components as dbc
from dash import Dash, Input, Output, State, callback, dcc, html

import dash_views as views
from dash_data import get_conn

log = logging.getLogger(__name__)

FONT = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, FONT],
    suppress_callback_exceptions=True,  # the controls of a tab exist only while it is open
    title="Menu to Movement",
    update_title=None,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server  # what gunicorn serves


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
            html.Header(
                className="m2m-header",
                children=[
                    html.Div(
                        [
                            html.H1("Menu to Movement", className="m2m-title"),
                            html.P("What does a restaurant meal cost in exercise?", className="m2m-sub"),
                        ]
                    ),
                    html.Code("minutes = kcal / (MET × weight in kg) × 60", className="m2m-formula"),
                ],
            ),
            html.Div(
                className="m2m-layout",
                children=[
                    html.Aside(
                        className="m2m-panel m2m-side",
                        children=[
                            html.H2("Your body", className="m2m-h2"),
                            html.Label("Weight", htmlFor="weight", className="m2m-field-label"),
                            html.Div(id="weight-readout", className="m2m-readout"),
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
                    ),
                    html.Main(
                        className="m2m-panel m2m-main",
                        children=[
                            dbc.Tabs(
                                id="tabs",
                                active_tab="meal",
                                children=[dbc.Tab(label=label, tab_id=tab_id) for tab_id, label in views.TABS],
                            ),
                            html.Div(id="tab-body", className="m2m-body"),
                        ],
                    ),
                ],
            ),
        ],
    )


app.layout = page  # a function: Dash calls it on every page load


# ---- the page ---------------------------------------------------------------------------


@callback(Output("weight-readout", "children"), Input("weight", "value"))
def show_weight(weight):
    return [html.Span(f"{int(weight or views.DEFAULT_WEIGHT)}", className="m2m-readout-number"), " kg"]


@callback(Output("tab-body", "children"), Input("tabs", "active_tab"))
def show_tab(tab):
    if tab == "compare":
        return safe("Compare chains", views.compare_controls)
    if tab == "explore":
        return safe("Explore", views.explore_controls)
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
    State("meal-restaurant", "value"),
)
def meal_result(item_id, weight, extra, restaurant):
    return safe("Meal", views.meal_result, restaurant, item_id, weight or views.DEFAULT_WEIGHT, extra or "")


# ---- Compare chains ---------------------------------------------------------------------


@callback(
    Output("compare-result", "children"),
    Input("compare-activity", "value"),
    Input("weight", "value"),
)
def compare_result(code, weight):
    return safe("Compare chains", views.compare_result, code, weight or views.DEFAULT_WEIGHT)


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
    State("explore-term", "value"),
)
def explore_result(code, minutes, restaurant, weight, term):
    return safe(
        "Explore",
        views.explore_result,
        term or "",
        code,
        minutes or 30,
        restaurant or "All",
        weight or views.DEFAULT_WEIGHT,
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8050, debug=False)
