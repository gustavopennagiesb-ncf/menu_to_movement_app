"""What the Dash app shows, as plain functions.

Each function takes a connection and ordinary values and returns Dash components. None of
them knows about callbacks, so a test can call one with a fake connection and read the result,
and `app_dash.py` stays a thin layer that only wires inputs to these.

Nothing here builds a string of HTML. Text goes into components, and React escapes it, so a
chain called `BJ's <b>` or an item with an ampersand in it is shown as it is.
"""

from __future__ import annotations

import logging
import math
import re
import textwrap

import dash_bootstrap_components as dbc
import pandas as pd
import plotly.graph_objects as go
from dash import dash_table, dcc, html

import queries as q
from calc import (
    DAILY_VALUES,
    WALK_KMH,
    game_equivalent,
    max_kcal_for_budget,
    minutes_needed,
    pct_without_calories,
    tray_nutrients,
    walk_km,
    walk_steps,
)
from shared import (
    _with_minutes,
    AUTH_MESSAGE,
    BLOCKED_MESSAGE,
    COLUMN_TITLES,
    DB_DOWN_MESSAGE,
    DRIVER_MISSING_MESSAGE,
    JOGGING_CODE,
    PASSWORD_IS_A_URL_MESSAGE,
    QUALITY_CHART_COLUMN,
    TIMEOUT_MESSAGE,
    _short,
    assumptions_markdown,
    is_auth_error,
    is_blocked_after_failures,
    is_connection_error,
    is_missing_secrets,
    is_query_timeout,
    item_labels,
    minutes_text,
    missing_module_name,
    password_is_a_connection_string,
    safe_error_text,
    settings_shape,
)

log = logging.getLogger(__name__)

# One place for the colours the charts need, because a Plotly figure cannot read a CSS file.
# `assets/style.css` has the same values as variables; change both together.
ACCENT = "#C2410C"  # food: calories, menus
MOVE = "#15803D"    # movement: minutes of activity
INK = "#1C1917"
MUTED = "#6B645F"
LINE = "#E8E0DA"

DEFAULT_RESTAURANT = "McDonald's"
DEFAULT_ITEM = "Big Mac"
DEFAULT_WEIGHT = 70

SETTINGS_MISSING_MESSAGE = (
    "The app has no database settings. Where it is hosted, set DB_HOST, DB_PORT, DB_USER, "
    "DB_PASSWORD and DB_NAME as five separate values, never as one connection string. "
    "Locally it reads `.streamlit/secrets.toml`, the same file the Streamlit version uses."
)

# A small picture for each activity makes the cards easier to scan. The four defaults have their
# own; any other activity gets one from its Compendium group, and a plain dot if none fits.
ACTIVITY_ICONS = {"15605": "\u26bd", "15610": "\u26bd", "12020": "\U0001F3C3", "17160": "\U0001F6B6"}
GROUP_ICONS = {
    "Bicycling": "\U0001F6B4", "Running": "\U0001F3C3", "Walking": "\U0001F6B6", "Sports": "\U0001F3C5",
    "Water Activities": "\U0001F3CA", "Winter Activities": "\u26f7\ufe0f", "Dancing": "\U0001F483",
    "Conditioning Exercise": "\U0001F3CB\ufe0f", "Home Activities": "\U0001F9F9",
    "Lawn and Garden": "\U0001F33F", "Music Playing": "\U0001F3B5",
}


# Food icons, picked from the item's name first (the menu category is often too broad, a
# "Sandwiches" item can be a wrap or a burger) and from its category when the name says nothing.
FOOD_WORDS = (
    (("burger", "whopper", "big mac", "quarter pounder", "slider", "krystal", "baconator"), "\U0001F354"),
    (("pizza", "calzone", "stromboli"), "\U0001F355"),
    (("taco", "burrito", "quesadilla", "nacho", "chalupa"), "\U0001F32E"),
    (("salad", "bowl"), "\U0001F957"),
    (("fries", "potato", "tots", "hash brown"), "\U0001F35F"),
    (("nugget", "chicken", "wing", "tender", "strip"), "\U0001F357"),
    (("hot dog", "corn dog", "pretzel dog"), "\U0001F32D"),
    (("shake", "blizzard", "sundae", "ice cream", "frosty", "cone", "mcflurry"), "\U0001F366"),
    (("cookie", "brownie"), "\U0001F36A"),
    (("donut", "doughnut"), "\U0001F369"),
    (("cake", "pie", "cheesecake"), "\U0001F370"),
    (("coffee", "latte", "cappuccino", "mocha", "espresso", "americano", "macchiato", "cold brew"), "\u2615"),
    (("soda", "coke", "cola", "sprite", "lemonade", "tea", "slurpee", "juice", "smoothie", "drink", "frappuccino", "frappe", "refresher", "chai", "matcha"), "\U0001F964"),
    (("pancake", "waffle", "french toast"), "\U0001F95E"),
    (("egg", "omelet", "breakfast", "biscuit", "muffin", "bagel", "croissant", "mcmuffin", "scone", "danish"), "\U0001F373"),
    (("sandwich", "sub", "wrap", "melt", "panini", "hoagie"), "\U0001F96A"),
    (("soup", "chili", "chowder"), "\U0001F372"),
    (("pasta", "spaghetti", "fettuccine", "alfredo", "mac & cheese", "lasagna", "noodle"), "\U0001F35D"),
    (("shrimp", "fish", "salmon", "crab", "lobster", "tilapia"), "\U0001F364"),
    (("steak", "sirloin", "ribeye", "rib eye", "ribs", "brisket"), "\U0001F969"),
    (("rice", "fried rice", "orange chicken"), "\U0001F35A"),
)
CATEGORY_ICONS = {
    "Burgers": "\U0001F354", "Pizza": "\U0001F355", "Salads": "\U0001F957", "Sandwiches": "\U0001F96A",
    "Fried Potatoes": "\U0001F35F", "Beverages": "\U0001F964", "Desserts": "\U0001F370",
    "Baked Goods": "\U0001F950", "Soup": "\U0001F372", "Appetizers & Sides": "\U0001F35F",
    "Entrees": "\U0001F37D\ufe0f",
}


SHORT_WORD = 4  # a word this short must start a word in the name: "tea" is not in "steak"


def _food_word(word: str) -> re.Pattern:
    escaped = re.escape(word)
    return re.compile(rf"\b{escaped}" if len(word) <= SHORT_WORD else escaped)


FOOD_PATTERNS = tuple((tuple(_food_word(w) for w in words), icon) for words, icon in FOOD_WORDS)


def food_icon(item_name: str, category: str | None = None) -> str:
    """An emoji for a menu item; decoration only, never read by a formula."""
    name = (item_name or "").lower()
    for patterns, icon in FOOD_PATTERNS:
        if any(p.search(name) for p in patterns):
            return icon
    return CATEGORY_ICONS.get(category or "", "\U0001F37D\ufe0f")


def activity_icon(code, heading=None) -> str:
    """The emoji shown next to an activity name; decoration only, never read by a formula."""
    return ACTIVITY_ICONS.get(str(code)) or GROUP_ICONS.get(str(heading or ""), "\u2022")


TABS = (
    ("meal", "Meal"),
    ("compare", "Compare chains"),
    ("explore", "Explore"),
    ("changed", "What changed"),
    ("quality", "Data quality"),
)


# ---- small pieces -----------------------------------------------------------------------


def heading(text: str, icon: str | None = None) -> html.H3:
    """A section heading; `icon` is decoration before it, hidden from screen readers."""
    if not icon:
        return html.H3(text, className="m2m-h3")
    return html.H3([html.Span(icon, className="m2m-h3-icon", **{"aria-hidden": "true"}), text], className="m2m-h3")


def caption(*children) -> html.P:
    return html.P(list(children), className="m2m-caption")


def field(label: str, control, field_id: str | None = None) -> html.Div:
    return html.Div(
        [html.Label(label, className="m2m-field-label", htmlFor=field_id), control],
        className="m2m-field",
    )


def stat_card(label: str, value: str, hint: str | None = None, icon: str | None = None,
              tone: str | None = None) -> html.Div:
    """A labelled number. `icon` is decoration beside the label; `tone` colours the top border."""
    children = [
        html.Div(
            ([html.Span(icon, className="m2m-stat-icon", **{"aria-hidden": "true"}), " "] if icon else []) + [label],
            className="m2m-card-label",
        ),
        html.Div(value, className="m2m-card-value"),
    ]
    if hint:
        children.append(html.Div(hint, className="m2m-card-hint"))
    return html.Div(children, className="m2m-card" + (f" m2m-stat m2m-tone-{tone}" if tone else ""))


def hero(item_name: str, kcal: float, restaurant: str, headline: tuple | None = None, chips=None) -> html.Div:
    """The item is the heading; where it comes from and its calories sit under it. `headline`
    is (minutes, activity): the one number the reader came for, set large on the right."""
    children = [
        html.Div(food_icon(item_name), className="m2m-food-badge", **{"aria-hidden": "true"}),
        html.H2(item_name, className="m2m-hero-title"),
        html.Div(
            [
                html.Span(restaurant, className="m2m-hero-place"),
                html.Span(f"{kcal:,.0f} kcal", className="m2m-pill"),
            ],
            className="m2m-hero-meta",
        ),
    ]
    if headline is None:
        return html.Div(children, className="m2m-hero")
    minutes, activity = headline[0], headline[1]
    icon = headline[2] if len(headline) > 2 else None
    big = html.Div(
        [
            html.Div(
                [html.Span(minutes_text(minutes), className="m2m-big-number"), html.Span(" min", className="m2m-big-unit")],
                className="m2m-big-value",
            ),
            html.Div(
                ([html.Span(icon, className="m2m-icon", **{"aria-hidden": "true"}), " "] if icon else [])
                + [f"of {activity.lower()} uses the same energy"],
                className="m2m-big-label",
            ),
        ],
        className="m2m-big",
    )
    parts = [html.Div(children, className="m2m-hero-text"), big]
    if chips:
        parts.append(html.Div(chips, className="m2m-chips"))
    return html.Div(parts, className="m2m-hero m2m-hero-split")


def result_card(minutes: float, activity: str) -> html.Div:
    """Whole minutes, but a real cost never reads as 0: see `shared.minutes_text`."""
    return html.Div(
        [
            html.Div(activity, className="m2m-card-label"),
            html.Div(
                [html.Span(minutes_text(minutes), className="m2m-card-number"), html.Span(" min", className="m2m-card-unit")],
                className="m2m-card-value",
            ),
        ],
        className="m2m-card m2m-result",
    )


def intensity(met: float) -> str:
    """Light, moderate or vigorous, by the usual cut-offs for MET: under 3, 3 to under 6, 6 and up
    (the physical-activity guidelines use the same ones). A label only; no formula uses it."""
    if met < 3:
        return "Light"
    return "Moderate" if met < 6 else "Vigorous"


INTENSITY_RANGES = (("Light", "under 3 MET"), ("Moderate", "3 to under 6 MET"), ("Vigorous", "6 MET or more"))


def met_guide(defaults: pd.DataFrame) -> html.Details:
    """A folded cheat sheet: what MET means, the three levels and, as examples, the activities
    of the database that fall in each (the four shown by default, so every MET is a live value)."""
    cells = []
    for level, rng in INTENSITY_RANGES:
        names = [f"{a['activity']} ({float(a['met_value']):g})" for _, a in defaults.iterrows()
                 if intensity(float(a["met_value"])) == level]
        cells.append(
            html.Div(
                [
                    html.Div(level, className=f"m2m-card-label m2m-level-{level.lower()}"),
                    html.Div(rng, className="m2m-guide-range"),
                    html.Div(", ".join(names) if names else "None of the four shown here", className="m2m-card-hint"),
                ],
                className="m2m-card m2m-guide-card",
            )
        )
    return html.Details(
        [
            html.Summary("What is MET? A short guide", className="m2m-summary-small"),
            html.Div(
                [
                    html.P(
                        "MET means metabolic equivalent. 1 MET is the energy you use sitting at rest; "
                        "an activity at 7 MET uses seven times that. The Compendium of Physical Activities "
                        "gives one MET value to each of its 1,111 activities.",
                        className="m2m-guide-text",
                    ),
                    html.P(
                        "In the formula, a higher MET means fewer minutes: at the same weight, an activity "
                        "with twice the MET burns the meal in half the time.",
                        className="m2m-guide-text",
                    ),
                    html.Div(cells, className="m2m-guide-grid"),
                    caption("The three levels are the usual cut-offs; the app uses them only as a label."),
                ]
            ),
        ],
        className="m2m-details-quiet",
    )


def hours_text(minutes: float) -> str:
    """'2 h 12 min' for a long cost; empty under an hour, where the minutes already say it."""
    whole = round(minutes)
    if whole < 60:
        return ""
    hours, rest = divmod(whole, 60)
    return f"about {hours} h {rest} min" if rest else f"about {hours} h"


def duration_text(minutes: float) -> str:
    """'2 h 19 min' from an hour up, '45 min' below: easier to read on a chart than 139."""
    whole = round(minutes)
    if whole < 60:
        return f"{whole} min"
    hours, rest = divmod(whole, 60)
    return f"{hours} h {rest:02d} min" if rest else f"{hours} h"


def activity_card(row, longest: float, *, lead: bool = False, picked: bool = False) -> html.Div:
    """One activity as a card: name, the minutes it takes, the effort (MET) and a bar that shows
    how long it is next to the longest activity shown. A real cost never reads as 0."""
    minutes = float(row["minutes_exact"])
    share = 0.0 if longest <= 0 else max(3.0, min(100.0, minutes / longest * 100))
    met = float(row["met_value"])
    level = intensity(met)
    tags = [html.Span(level, className=f"m2m-tag m2m-level-{level.lower()}", title="Intensity from the MET value"),
            html.Span(f"MET {met:g}", className="m2m-tag")]
    if lead:
        tags.append(html.Span("used for the big number", className="m2m-tag m2m-tag-lead"))
    if picked:
        tags.append(html.Span("your pick", className="m2m-tag m2m-tag-pick"))
    hours = hours_text(minutes)
    code = str(row.get("activity_code", ""))
    if code == WALKING_CODE and minutes > 0:
        steps = f"about {walk_steps(minutes):,} steps"
        hours = f"{hours} \u00b7 {steps}" if hours else steps
    icon = activity_icon(code, row.get("major_heading"))
    return html.Div(
        [
            html.Div(
                [html.Span(icon, className="m2m-icon", **{"aria-hidden": "true"}), " ", row["activity"]],
                className="m2m-card-label",
            ),
            html.Div(
                [html.Span(minutes_text(minutes), className="m2m-card-number"), html.Span(" min", className="m2m-card-unit")],
                className="m2m-card-value",
            ),
            html.Div(hours or "\u00a0", className="m2m-act-hours"),
            html.Div(html.Div(style={"width": f"{share:.0f}%"}, className="m2m-bar-fill"), className="m2m-bar m2m-act-bar"),
            html.Div(tags, className="m2m-tags"),
        ],
        className="m2m-card m2m-result m2m-act" + (" m2m-act-lead" if lead else ""),
    )


def notice(message: str, color: str = "info") -> dbc.Alert:
    return dbc.Alert(message, color=color, className="m2m-alert")


LABEL_WIDTH = 30  # characters per line before a chart label wraps


def wrap_label(text: str, width: int = LABEL_WIDTH) -> str:
    """A long label broken into lines, so it does not take the bars' room.

    The Compendium's descriptions run to 80 characters ("Swimming, crawl, fast speed, ~75
    yards/minute, vigorous effort"), and on one line they squeeze the plot to a third."""
    return "<br>".join(textwrap.wrap(str(text), width) or [""])


def chart_height(labels, *, row: int = 34, base: int = 56, width: int = LABEL_WIDTH) -> int:
    """Pixels for a bar chart: a row each, taller for the labels that wrap."""
    lines = [max(1, len(textwrap.wrap(str(label), width))) for label in labels]
    return base + sum(max(row, 16 * n + 20) for n in lines)


def bar_figure(
    frame: pd.DataFrame,
    category: str,
    value: str,
    axis_title: str,
    *,
    height: int,
    fmt: str = ",.0f",
    hover: dict | None = None,
    labels: list[str] | None = None,
    colors: list[str] | None = None,
) -> go.Figure:
    """Horizontal bars, first row at the top, with each value written at the end of its bar.

    The axes are fixed, so scrolling over the chart scrolls the page and never zooms it: a
    chart that rewrites its own axis under the cursor shows numbers that are not true, and
    this one gets recorded on video.
    """
    values = pd.to_numeric(frame[value]).astype(float)
    custom = None
    template = "%{y}: %{x:" + fmt + "}<extra></extra>"
    if hover:
        custom = frame[list(hover)].to_numpy()
        extras = "".join(
            f"<br>{title}: %{{customdata[{i}]:,.0f}}" for i, title in enumerate(hover.values())
        )
        template = "%{y}: %{x:" + fmt + "}" + extras + "<extra></extra>"

    fig = go.Figure(
        go.Bar(
            x=values,
            y=[wrap_label(c) for c in frame[category]],
            orientation="h",
            marker_color=colors if colors is not None else ACCENT,
            text=labels if labels is not None else values,
            texttemplate="%{text}" if labels is not None else "%{text:" + fmt + "}",
            textposition="outside",
            textfont=dict(color=INK, size=12),
            cliponaxis=False,
            customdata=custom,
            hovertemplate=template,
        )
    )
    top = float(values.max()) if len(values) else 1.0
    fig.update_layout(
        height=height,
        margin=dict(l=0, r=56, t=4, b=14),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Geist, system-ui, sans-serif", color=INK, size=12),
        bargap=0.35,
        xaxis=dict(
            title=dict(text=axis_title, font=dict(color=MUTED)),
            range=[0, top * 1.08 if top > 0 else 1],
            fixedrange=True,
            automargin=True,
            gridcolor=LINE,
            zeroline=False,
            tickfont=dict(color=MUTED),
        ),
        yaxis=dict(autorange="reversed", fixedrange=True, automargin=True, tickfont=dict(color=INK)),
    )
    return fig


def chart(figure: go.Figure, height: int) -> html.Div:
    """The graph component loads after the rest of the page. Its box is reserved here, so the
    text below it does not jump when the chart arrives."""
    return html.Div(
        dcc.Graph(
            figure=figure,
            config={"displayModeBar": False, "scrollZoom": False, "doubleClick": False},
            style={"height": f"{height}px"},
            className="m2m-graph",
        ),
        className="m2m-graph-box",
        style={"minHeight": f"{height}px"},
    )


def simple_table(frame: pd.DataFrame, columns: list[str], numeric: set[str]) -> html.Div:
    """A small read-only table. Column names are renamed through `COLUMN_TITLES`."""
    head = html.Thead(
        html.Tr(
            [
                html.Th(COLUMN_TITLES.get(c, c), className="m2m-num" if c in numeric else "")
                for c in columns
            ]
        )
    )
    body = html.Tbody(
        [
            html.Tr(
                [
                    html.Td(
                        f"{float(row[c]):,.0f}" if c in numeric else str(row[c]),
                        className="m2m-num" if c in numeric else "",
                    )
                    for c in columns
                ]
            )
            for _, row in frame.iterrows()
        ]
    )
    return html.Div(html.Table([head, body], className="m2m-table"), className="m2m-table-wrap")


def sortable_table(frame: pd.DataFrame, numeric: set[str], page_size: int = 12) -> dash_table.DataTable:
    """A table the reader can sort by clicking a column heading."""
    return dash_table.DataTable(
        data=frame.to_dict("records"),
        columns=[
            {"name": COLUMN_TITLES.get(c, c), "id": c, "type": "numeric" if c in numeric else "text",
             "format": {"specifier": ",.0f"} if c in numeric else None}
            for c in frame.columns
        ],
        sort_action="native",
        page_size=page_size,
        style_as_list_view=True,
        style_header={"fontWeight": "600", "backgroundColor": "#FDFBF7", "color": INK, "border": "none",
                      "borderBottom": f"1px solid {LINE}"},
        style_cell={"fontFamily": "Geist, system-ui, sans-serif", "fontSize": "14px", "padding": "8px 10px",
                    "border": "none", "borderBottom": f"1px solid {LINE}", "textAlign": "left",
                    "maxWidth": "320px", "overflow": "hidden", "textOverflow": "ellipsis"},
        style_cell_conditional=[{"if": {"column_id": c}, "textAlign": "right"} for c in numeric],
    )


# ---- when something fails ---------------------------------------------------------------


def error_view(label: str, exc: BaseException, conn=None) -> dbc.Alert:
    """A message in place of a traceback. The same rules as the Streamlit app's `guarded`.

    Only the exception class and a redacted copy of its message reach the page: a driver's
    own words can carry the host, the user or the whole connection string. The full error
    goes to the server log, where only the team can read it."""
    log.error("%s failed", label, exc_info=exc)
    engine = getattr(conn, "engine", None)
    detail: list = []

    module = missing_module_name(exc)
    if module:
        message = DRIVER_MISSING_MESSAGE
        detail.append(f"The missing module is `{module}`.")
    elif is_missing_secrets(exc):
        message = SETTINGS_MISSING_MESSAGE
        detail.append(f"Error type: {type(exc).__name__}.")
    elif is_blocked_after_failures(exc):
        message = BLOCKED_MESSAGE
        detail.append(f"{type(exc).__name__}: {safe_error_text(exc)}")
    elif is_query_timeout(exc):
        message = TIMEOUT_MESSAGE
        detail.append(f"Error type: {type(exc).__name__}.")
    elif is_auth_error(exc):
        refused_url = engine is not None and password_is_a_connection_string(engine)
        message = PASSWORD_IS_A_URL_MESSAGE if refused_url else AUTH_MESSAGE
        if engine is not None:
            detail.append(settings_shape(engine))
        detail.append(f"{type(exc).__name__}: {safe_error_text(exc)}")
    elif is_connection_error(exc):
        message = DB_DOWN_MESSAGE
        detail.append(f"{type(exc).__name__}: {safe_error_text(exc)}")
    else:
        message = f"{label} could not be loaded."
        detail.append(f"The other tabs may still work. Error type: {type(exc).__name__}.")

    return dbc.Alert(
        [
            html.P(message, className="m2m-alert-text"),
            *[html.P(d, className="m2m-alert-detail") for d in detail if d],
            html.A("Reload the page to try again", href="/", className="alert-link"),
        ],
        color="warning",
        className="m2m-alert",
    )


# ---- Meal -------------------------------------------------------------------------------


def pick_default_item(items: pd.DataFrame, restaurant: str):
    """The item to show first: the Big Mac at McDonald's, the check the project is built on,
    otherwise simply the first one. Returns a menu_item_id, or None when there are no items."""
    if items.empty:
        return None
    if restaurant == DEFAULT_RESTAURANT:
        match = items[items["item_name"].astype(str).str.lower() == DEFAULT_ITEM.lower()]
        if not match.empty:
            return int(match.iloc[0]["menu_item_id"])
    return int(items.iloc[0]["menu_item_id"])


def own_food_form(conn=None) -> html.Details:
    """Something eaten that is not on a menu: type the label in, or pick a food an earlier
    reader shared (after the owner approved it). It joins the order like any item. Typed foods
    stay in this browser session unless the reader ticks "share", which sends them for review."""
    saved = []
    if conn is not None:
        try:
            saved = [
                {"label": f"{r['food_name']} ({r['calories']:,.0f} kcal)", "value": int(r["user_food_id"])}
                for _, r in q.list_saved_foods(conn).iterrows()
            ]
        except Exception:  # the form must still work, typed in by hand, when the list is unavailable
            saved = []

    def number(field_id: str, label: str, unit: str, required: bool = False):
        return field(
            f"{label} ({unit})" + ("" if required else ", optional"),
            dcc.Input(id=field_id, type="number", min=0, step="any", inputMode="decimal",
                      className="m2m-input"),
            field_id,
        )

    return html.Details(
        [
            html.Summary("Ate something that is not on the menu? Add it from its label", className="m2m-summary"),
            html.Div(
                [
                    html.Div(
                        [
                            field(
                                "Foods shared by others",
                                dcc.Dropdown(id="saved-food", options=saved, value=None, clearable=True,
                                             placeholder="Choose a saved food" if saved else "None saved yet"),
                                "saved-food",
                            ),
                            dbc.Button("Add saved food", id="add-saved", color="secondary", outline=True,
                                       className="m2m-btn-quiet"),
                        ],
                        className="m2m-saved-row",
                    ),
                    html.Hr(className="m2m-rule"),
                    html.Div(
                        [
                            field("Name", dcc.Input(id="custom-name", type="text", maxLength=60,
                                                    placeholder="Monster Energy", className="m2m-input"), "custom-name"),
                            number("custom-calories", "Calories", "kcal", required=True),
                        ],
                        className="m2m-row-2",
                    ),
                    html.Div(
                        [
                            number("custom-sodium", "Sodium", "mg"),
                            number("custom-fat", "Total fat", "g"),
                            number("custom-fiber", "Fiber", "g"),
                            number("custom-protein", "Protein", "g"),
                        ],
                        className="m2m-row-4",
                    ),
                    dcc.Checklist(
                        id="custom-share",
                        options=[{"label": " Also share this food with others (the owner checks it first)", "value": "share"}],
                        value=[],
                        className="m2m-check",
                        inputClassName="m2m-check-input",
                    ),
                    html.Div(
                        [
                            dbc.Button(
                                ["Add this food", html.Span(className="m2m-btn-icon", **{"aria-hidden": "true"})],
                                id="add-custom", color="primary", className="m2m-btn",
                            ),
                            html.Span(id="custom-message", className="m2m-caption m2m-inline", **{"aria-live": "polite"}),
                        ],
                        className="m2m-actions",
                    ),
                    caption("Calories are required. A nutrient you leave blank is not counted as zero. "
                            "Unless you tick the box, this food stays in your browser session and is not saved to the database. "
                    "Shared foods wait for review and appear in the list above once approved."),
                ],
                className="m2m-details-body",
            ),
        ],
        className="m2m-details",
    )


def meal_controls(conn) -> html.Div:
    restaurants = q.list_restaurants(conn)["restaurant_name"].tolist()
    if not restaurants:
        return notice("No restaurant has meals with calorie data for 2018.", "warning")
    start = DEFAULT_RESTAURANT if DEFAULT_RESTAURANT in restaurants else restaurants[0]
    return html.Div(
        [
            html.Div(
                [
                    field(
                        "Restaurant",
                        dcc.Dropdown(id="meal-restaurant", options=restaurants, value=start, clearable=False),
                        "meal-restaurant",
                    ),
                    field(
                        "Menu item",
                        dcc.Dropdown(id="meal-item", options=[], value=None, clearable=False),
                        "meal-item",
                    ),
                    html.Div(
                        [
                            dbc.Button(
                                ["Add to my order", html.Span(className="m2m-btn-icon", **{"aria-hidden": "true"})],
                                id="add-to-tray",
                                color="primary",
                                className="m2m-btn",
                            ),
                            # always present: Dash will not run a callback whose Input is missing
                            dbc.Button("Clear order", id="clear-tray", color="link", className="m2m-remove"),
                        ],
                        className="m2m-actions m2m-actions-bar",
                    ),
                ],
                className="m2m-buildbar",
            ),
            html.Div([own_food_form(conn), activity_group_controls(conn)], className="m2m-tools"),
            dcc.Loading(html.Div(id="meal-result"), type="dot", color=ACCENT),
            dcc.Loading(html.Div(id="tray-result"), type="dot", color=ACCENT),
        ]
    )


def activity_group_controls(conn) -> html.Details:
    """Pick a Compendium group, then an activity in it: housework, dancing, bicycling and the
    rest of the 1,111 activities, not only the four we start with."""
    groups = q.list_activity_groups(conn)
    options = [
        {"label": f"{row['major_heading']} ({int(row['activities'])})", "value": row["major_heading"]}
        for _, row in groups.iterrows()
    ]
    return html.Details(
        [
            html.Summary("Compare with something you already do", className="m2m-summary"),
            html.Div(
                html.Div(
                    [
                        field("Activity group", dcc.Dropdown(id="meal-group", options=options, value=None,
                                                             placeholder="Choose a group", clearable=True), "meal-group"),
                        field("Activity", dcc.Dropdown(id="meal-activity", options=[], value=None,
                                                       placeholder="Choose an activity", clearable=True), "meal-activity"),
                        field(
                            "Or search by word",
                            dcc.Input(id="meal-extra", type="text", value="", debounce=True,
                                      placeholder="cycling, swimming", className="m2m-input"),
                            "meal-extra",
                        ),
                    ],
                    className="m2m-row-3",
                ),
                className="m2m-details-body",
            ),
        ],
        className="m2m-details",
    )


def group_activity_options(conn, heading) -> list[dict]:
    """The activities of one group, highest effort first. No group chosen, no options."""
    if not heading:
        return []
    acts = q.activities_in_group(conn, heading)
    return [
        {"label": f"{textwrap.shorten(str(row['activity_description']), 70, placeholder='...')} "
                  f"(MET {float(row['met_value']):g})",
         "value": row["activity_code"], "title": str(row["activity_description"])}
        for _, row in acts.iterrows()
    ]


def meal_item_options(conn, restaurant: str):
    """The menu items for one restaurant, as dropdown options, and which one to show first."""
    items = q.list_items(conn, restaurant)
    labels = item_labels(items)
    options = [{"label": label, "value": item_id} for item_id, label in labels.items()]
    return options, pick_default_item(items, restaurant)


TRACK_STEP = 30  # minutes between two tick marks on the race track


LONG_TRACK = 150  # past this, ticks every hour so their labels still fit on a phone


def track_step(longest: float) -> int:
    """Minutes between two tick marks: 30, or 60 once the track is longer than 150 minutes."""
    return TRACK_STEP if float(longest) <= LONG_TRACK else 2 * TRACK_STEP


def track_end(longest: float) -> int:
    """Where the track stops: the longest activity rounded up to the next tick (30 at least)."""
    step = track_step(longest)
    return max(TRACK_STEP, math.ceil(max(float(longest), 0.0) / step) * step)


def race_track(shown: pd.DataFrame, lead_code: str = "") -> html.Div:
    """One lane per activity, with the activity's icon standing at its minutes on a track marked
    every 30 minutes. The position is a CSS left offset, so when the weight changes the
    runners move to their new place (a CSS transition). Same numbers as the cards below."""
    longest = float(shown["minutes_exact"].max()) if len(shown) else 0.0
    end, step = track_end(longest), track_step(longest)
    scale = html.Div(
        [html.Span(f"{t}", className="m2m-tick", style={"left": f"{t / end * 100:.2f}%"}) for t in range(0, end + 1, step)]
        + [html.Span("min", className="m2m-tick-unit")],
        className="m2m-track-scale", **{"aria-hidden": "true"},
    )
    lanes = []
    for i, (_, a) in enumerate(shown.iterrows()):
        minutes = float(a["minutes_exact"])
        where = f"{min(100.0, minutes / end * 100):.2f}%"
        icon = activity_icon(a.get("activity_code"), a.get("major_heading"))
        lead = str(a.get("activity_code")) == str(lead_code)
        lanes.append(
            html.Div(
                [
                    html.Div(
                        [html.Span(icon, className="m2m-lane-icon", **{"aria-hidden": "true"}),
                         html.Span(a["activity"], className="m2m-lane-name")],
                        className="m2m-lane-label",
                    ),
                    html.Div(
                        [
                            html.Div(className="m2m-lane-trail", style={"width": where}),
                            html.Div(
                                [html.Span(f"{minutes_text(minutes)} min", className="m2m-runner-min"),
                                 html.Span(icon, className="m2m-runner-icon", **{"aria-hidden": "true"})],
                                className="m2m-runner", style={"left": where},
                            ),
                        ],
                        className="m2m-lane-track",
                    ),
                ],
                className="m2m-lane" + (" m2m-lane-lead" if lead else ""),
                style={"animationDelay": f"{i * 80}ms"},
            )
        )
    grid = html.Div(
        [html.Span(className="m2m-gridline", style={"left": f"{t / end * 100:.2f}%"}) for t in range(0, end + 1, step)],
        className="m2m-track-grid", **{"aria-hidden": "true"},
    )
    return html.Div(
        [scale, html.Div([grid, *lanes], className="m2m-lanes")],
        className="m2m-track", role="group", **{"aria-label": "Race track: minutes of each activity for this meal"},
    )


def empty_state(message: str, icon: str = "\U0001F37D\ufe0f") -> html.Div:
    """A friendly empty result: a big picture and one short line, instead of a plain alert."""
    return html.Div(
        [html.Div(icon, className="m2m-empty-icon", **{"aria-hidden": "true"}), html.P(message, className="m2m-empty-text")],
        className="m2m-empty", role="status",
    )


def meal_result(conn, restaurant: str, item_id, weight_kg: float, extra: str = "", picked=None) -> html.Div:
    items = q.list_items(conn, restaurant)
    if items.empty:
        return notice("No meals with calorie data for this restaurant in 2018.", "warning")
    if item_id is None:
        # the item list is still filling in; the database has answered, so nothing is wrong
        return html.Div()
    row = items[items["menu_item_id"] == item_id]
    if row.empty:
        return notice("Pick a menu item to see what it costs.")
    row = row.iloc[0]
    kcal = float(row["calories"])

    default_rows = q.default_activities(conn)
    if default_rows.empty:
        return notice(
            "The default activities are missing from the database, so no minutes can be shown.",
            "warning",
        )
    defaults = _with_minutes(default_rows, kcal, weight_kg)

    jog_row = defaults[defaults["activity_code"] == JOGGING_CODE]
    lead = jog_row.iloc[0] if not jog_row.empty else defaults.iloc[0]
    left: list = [
        heading("The item you picked", "\U0001F37D\ufe0f"),
        caption("This is a preview of the menu item chosen above. Press Add to my order to count it in your order."),
        hero(
            row["item_name"], kcal, restaurant,
            (lead["minutes_exact"], lead["activity"], activity_icon(lead["activity_code"])),
        ),
    ]

    jog = defaults[defaults["activity_code"] == JOGGING_CODE]
    if not jog.empty:
        whole = int(jog.iloc[0]["minutes"])
        unit = "minute" if whole == 1 else "minutes"
        left.append(caption(f"Jogging for {whole} {unit} is ", game_equivalent(jog.iloc[0]["minutes"]), "."))

    right: list = []
    shown = defaults
    own_codes: set = set()
    if picked:
        chosen = q.activity_by_code(conn, picked)
        if not chosen.empty:
            own_codes.add(str(picked))
            shown = pd.concat([defaults, _with_minutes(chosen, kcal, weight_kg)], ignore_index=True)
            shown = shown.drop_duplicates("activity_code")
    terms = [t.strip() for t in (extra or "").split(",") if t.strip()]
    if terms:
        found = pd.concat([q.search_activities(conn, t, limit=8) for t in terms], ignore_index=True)
        found = found.drop_duplicates("activity_code")
        if found.empty:
            right.append(notice("No activity found. Try another word."))
        else:
            own_codes.update(str(c) for c in found["activity_code"])
            shown = pd.concat([shown, _with_minutes(found, kcal, weight_kg)], ignore_index=True)
            shown = shown.drop_duplicates("activity_code")

    shown = shown.sort_values("minutes_exact", ascending=True)
    longest = float(shown["minutes_exact"].max())
    lead_code = str(lead["activity_code"])
    right += [
        heading("The same meal in other activities", "\U0001F3C1"),
        race_track(shown, lead_code),
        html.Div(
            [
                activity_card(a, longest, lead=str(a["activity_code"]) == lead_code,
                              picked=str(a["activity_code"]) in own_codes and str(a["activity_code"]) not in q.DEFAULT_ACTIVITY_CODES)
                for _, a in shown.iterrows()
            ],
            className="m2m-acts",
        ),
        caption("Gross estimate for the weight chosen at the top."),
        met_guide(defaults),
    ]
    return html.Div(
        [html.Div(left, className="m2m-split-left"), html.Div(right, className="m2m-split-right")],
        className="m2m-split",
    )


# ---- the tray ---------------------------------------------------------------------------

WALKING_CODE = "17160"  # Compendium: walking for pleasure, the walking card of the default four
NUTRIENT_LABELS = {
    "sodium": ("Sodium", "mg"),
    "sugar": ("Sugar", "g"),
    "protein": ("Protein", "g"),
    "total_fat": ("Total fat", "g"),
    "dietary_fiber": ("Fibre", "g"),
}


def nutrient_cards(nutrients: pd.DataFrame) -> html.Div:
    """One small card per nutrient: the total, its share of a daily value as a thin bar, and how
    many items could not be counted (a blank value is never a zero)."""
    cells = []
    for _, row in nutrients.iterrows():
        label, unit = NUTRIENT_LABELS[row["nutrient"]]
        has_share = not pd.isna(row["pct_daily"])
        share = f"{row['pct_daily']:,.0f}% of daily value" if has_share else "n/a (no daily value)"
        width = min(100.0, float(row["pct_daily"])) if has_share else 0.0
        cells.append(
            html.Div(
                [
                    html.Div(label, className="m2m-card-label"),
                    html.Div(f"{row['total']:,.0f} {unit}", className="m2m-nutrient-total"),
                    html.Div(html.Div(style={"width": f"{width:.0f}%"}, className="m2m-bar-fill"),
                             className="m2m-bar", **{"aria-hidden": "true"}),
                    html.Div(share, className="m2m-card-hint"),
                    html.Div(f"{int(row['left_out'])} of {int(row['items'])} not counted" if row["left_out"] else "",
                             className="m2m-card-hint m2m-not-counted"),
                ],
                className="m2m-card m2m-nutrient",
            )
        )
    return html.Div(cells, className="m2m-nutrients")


def nutrient_line(row, times: int) -> str:
    """One line of what a meal holds. A blank value, and a protein value that is impossible for
    its calories, read "n/a", never zero."""
    bits = []
    for name, (label, unit) in NUTRIENT_LABELS.items():
        value = pd.to_numeric(pd.Series([row[name]]), errors="coerce").iloc[0]
        if pd.isna(value) or (name == "protein" and value * 4 > float(row["calories"])):
            bits.append(f"{label} n/a")
        else:
            bits.append(f"{label} {float(value) * times:,.0f} {unit}")
    return " \u00b7 ".join(bits)


def meal_panel(row, times: int, order_kcal: float, defaults: pd.DataFrame, weight_kg: float) -> html.Div:
    """One meal of the order, on its own: calories, share of the order, minutes, nutrients."""
    item_id = int(row["menu_item_id"])
    kcal = float(row["calories"]) * times
    share = kcal / order_kcal * 100 if order_kcal else 0
    minutes = _with_minutes(defaults, kcal, weight_kg)
    lead_rows = minutes[minutes["activity_code"] == JOGGING_CODE]
    lead = lead_rows.iloc[0] if not lead_rows.empty else minutes.iloc[0]
    others = [f"{a['activity']} {minutes_text(a['minutes_exact'])}" for _, a in minutes.iterrows() if a["activity_code"] != lead["activity_code"]]
    name = f"{row['item_name']}" + (f" \u00d7 {times}" if times > 1 else "")
    return html.Div(
        [
            html.Div(
                [
                    html.H4(name, className="m2m-meal-name"),
                    html.Div(row["restaurant_name"], className="m2m-meal-place"),
                    html.Div(
                        [html.Span(f"{kcal:,.0f} kcal", className="m2m-pill"), html.Span(f"{share:,.0f}% of the order", className="m2m-meal-share")],
                        className="m2m-meal-badges",
                    ),
                ],
                className="m2m-meal-head",
            ),
            html.Div(
                [
                    html.Span(minutes_text(lead["minutes_exact"]), className="m2m-meal-big"),
                    html.Span(f" min of {lead['activity'].lower()}", className="m2m-meal-bigunit"),
                ],
            ),
            html.Div(" \u00b7 ".join(others) + " min", className="m2m-meal-line"),
            html.Div(nutrient_line(row, times), className="m2m-meal-line m2m-meal-nutrients"),
            dbc.Button("Remove one", id={"type": "tray-remove", "index": item_id}, color="link", size="sm", className="m2m-remove"),
        ],
        className="m2m-meal",
    )


OWN_FOOD_PLACE = "Your own food"
OWN_COLUMNS = ("sodium", "sugar", "protein", "total_fat", "dietary_fiber")


def own_food_frame(custom, ids) -> pd.DataFrame:
    """The foods the reader typed in, as rows shaped like `queries.tray_items`. A blank value
    stays missing (NaN), never zero. Own foods have negative ids; database items positive."""
    wanted = {int(i) for i in ids if int(i) < 0}
    rows = []
    for food in custom or []:
        if int(food["id"]) in wanted:
            rows.append(
                {
                    "menu_item_id": int(food["id"]),
                    "restaurant_name": OWN_FOOD_PLACE,
                    "item_name": food["name"],
                    "calories": float(food["calories"]),
                    **{c: (float("nan") if food.get(c) is None else float(food[c])) for c in OWN_COLUMNS},
                }
            )
    columns = ["menu_item_id", "restaurant_name", "item_name", "calories", *OWN_COLUMNS]
    return pd.DataFrame(rows, columns=columns)


def receipt_lines(frame: pd.DataFrame, counts: dict, kept: list) -> html.Div:
    """The order as receipt lines: icon, name, how many, and the calories of that line."""
    lines = []
    for i in dict.fromkeys(kept):
        row = frame[frame["menu_item_id"] == i].iloc[0]
        times = counts[i]
        name = f"{row['item_name']}" + (f" \u00d7 {times}" if times > 1 else "")
        lines.append(
            html.Div(
                [html.Span(food_icon(row["item_name"]), className="m2m-receipt-icon", **{"aria-hidden": "true"}),
                 html.Span(name, className="m2m-receipt-name"),
                 html.Span(className="m2m-receipt-dots", **{"aria-hidden": "true"}),
                 html.Span(f"{float(row['calories']) * times:,.0f} kcal", className="m2m-receipt-amount")],
                className="m2m-receipt-line",
            )
        )
    return html.Div(lines, className="m2m-receipt-lines")


def tray_result(conn, ids, weight_kg: float, picked=None, custom=None) -> html.Div:
    """Your order: totals in minutes and distance, and what is in it. An empty tray, or one
    whose items are no longer in the database, shows nothing, so the tab reads as before.
    `custom` holds the foods the reader typed in (negative ids), which sit beside menu items."""
    ids = [int(i) for i in (ids or [])]
    if not ids:
        return html.Div()
    database_ids = [i for i in ids if i > 0]
    database = q.tray_items(conn, database_ids) if database_ids else pd.DataFrame()
    own = own_food_frame(custom, ids)
    frame = pd.concat([f for f in (database, own) if not f.empty], ignore_index=True) if (len(database) or len(own)) else database
    if frame.empty:
        return html.Div()
    present = {int(i) for i in frame["menu_item_id"]}
    kept = [i for i in ids if i in present]
    counts = {i: kept.count(i) for i in present}
    rows = frame.set_index("menu_item_id").loc[kept].reset_index()
    kcal = float(rows["calories"].sum())

    default_rows = q.default_activities(conn)
    if default_rows.empty:
        return notice("The default activities are missing from the database, so no minutes can be shown.", "warning")
    defaults = _with_minutes(default_rows, kcal, weight_kg)
    cards = [result_card(a["minutes_exact"], a["activity"]) for _, a in defaults.iterrows()]
    if picked:
        chosen = q.activity_by_code(conn, picked)
        if not chosen.empty:
            extra = _with_minutes(chosen, kcal, weight_kg).iloc[0]
            cards.append(result_card(extra["minutes_exact"], extra["activity"]))

    lead_row = defaults[defaults["activity_code"] == JOGGING_CODE]
    lead = lead_row.iloc[0] if not lead_row.empty else defaults.iloc[0]
    count = len(kept)
    chips = list(cards)
    walking = defaults[defaults["activity_code"] == WALKING_CODE]
    if not walking.empty:
        km = walk_km(float(walking.iloc[0]["minutes_exact"]))
        chips.append(stat_card("Walking distance", f"{km:,.1f} km" if km >= 0.1 else "<0.1 km"))
    overview = html.Div(
        [
            html.Div(
                [
                    html.Div("Menu to Movement", className="m2m-receipt-brand"),
                    html.H3("Whole order", className="m2m-overview-title"),
                    html.Div(f"{count} item{'s' if count != 1 else ''}", className="m2m-overview-count"),
                ],
                className="m2m-receipt-head",
            ),
            receipt_lines(frame, counts, kept),
            html.Div(
                [html.Span("Total", className="m2m-receipt-label"),
                 html.Span(f"{kcal:,.0f} kcal", className="m2m-receipt-kcal")],
                className="m2m-receipt-total",
            ),
            html.Div(
                [
                    html.Div("Same energy as", className="m2m-receipt-label"),
                    html.Div(
                        [html.Span(minutes_text(lead["minutes_exact"]), className="m2m-big-number"), html.Span(" min", className="m2m-big-unit")],
                        className="m2m-big-value",
                    ),
                    html.Div(f"of {lead['activity'].lower()} for all of it", className="m2m-big-label"),
                ],
                className="m2m-receipt-pay",
            ),
            html.Div(chips, className="m2m-chips"),
        ],
        className="m2m-receipt m2m-overview",
    )
    shares = ", ".join(f"{k.replace('_', ' ')} {v:,.0f}" for k, v in DAILY_VALUES.items())
    parts: list = [
        heading("Your order", "\U0001F9FE"),
        overview,
        caption(f"Walking distance assumes {WALK_KMH:g} km/h (our assumption); the walking minutes come from the Compendium, which has no pace, so the two are independent."),
        html.H4("What is in the whole order", className="m2m-h4"),
        nutrient_cards(tray_nutrients(rows)),
        html.Details(
            [
                html.Summary("How these are counted", className="m2m-summary-small"),
                caption(
                    "Shares use adult daily values (FDA): ", shares, " (mg for sodium, g for the rest). ",
                    "Sugar has no share because our column is total sugar, not added sugar. ",
                    "An item with a missing value, or a protein value that is impossible for its calories, ",
                    "is not counted for that nutrient; the card says how many.",
                ),
            ],
            className="m2m-details-quiet",
        ),
        heading("Meal by meal", "\U0001F374"),
        html.Div(
            [
                meal_panel(frame[frame["menu_item_id"] == i].iloc[0], counts[i], kcal, default_rows, weight_kg)
                for i in dict.fromkeys(kept)
            ],
            className="m2m-meals",
        ),
    ]
    return html.Div(parts, className="m2m-tray")


# ---- What changed -----------------------------------------------------------------------

DOWN_COLOR = "#57534E"  # a bar that went down; up uses the accent
CHAINS_SHOWN = 10  # the chains that fell most and the chains that rose most


def change_figure(frame: pd.DataFrame, category: str, value: str, axis_title: str, *, height: int) -> go.Figure:
    """Signed horizontal bars: right of zero is up, left is down. Fixed axes, like `bar_figure`."""
    values = pd.to_numeric(frame[value]).astype(float)
    reach = max(float(values.abs().max()) if len(values) else 1.0, 1.0) * 1.2
    fig = go.Figure(
        go.Bar(
            x=values,
            y=[wrap_label(c) for c in frame[category]],
            orientation="h",
            marker_color=[ACCENT if v >= 0 else DOWN_COLOR for v in values],
            text=values,
            texttemplate="%{text:+,.0f}",
            textposition="outside",
            textfont=dict(color=INK, size=12),
            cliponaxis=False,
            hovertemplate="%{y}: %{x:+,.0f} kcal<extra></extra>",
        )
    )
    fig.update_layout(
        height=height,
        margin=dict(l=0, r=56, t=4, b=14),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Geist, system-ui, sans-serif", color=INK, size=12),
        bargap=0.35,
        xaxis=dict(
            title=dict(text=axis_title, font=dict(color=MUTED)),
            range=[-reach, reach],
            fixedrange=True,
            automargin=True,
            gridcolor=LINE,
            zeroline=True,
            zerolinecolor=INK,
            tickfont=dict(color=MUTED),
        ),
        yaxis=dict(autorange="reversed", fixedrange=True, automargin=True, tickfont=dict(color=INK)),
    )
    return fig


def _share(part: int, whole: int) -> str:
    return f"{part / whole * 100:.0f}% of pairs" if whole else ""


def changed_result(conn) -> html.Div:
    """Did the same dish get bigger between 2017 and 2018? Every count comes from the database;
    the four judgement calls (size rule, 50 kcal, 20 items, Starbucks) are written out below."""
    summary = q.change_summary(conn)
    if summary.empty or int(summary.iloc[0]["pairs"]) == 0:
        return notice("No item has calories in both 2017 and 2018, so there is nothing to compare.", "warning")
    s = summary.iloc[0]
    pairs = int(s["pairs"])
    removed = int(s["size_changes"])

    parts: list = [
        html.P(
            f"{pairs:,} menu items have a calorie value in both years. We compare each item with itself, "
            f"so a chain that added or dropped dishes does not count as a chain that changed them.",
            className="m2m-lede",
        ),
        html.Div(
            [
                stat_card("Unchanged", f"{int(s['unchanged']):,}", _share(int(s["unchanged"]), pairs)),
                stat_card("Went up", f"{int(s['up']):,}", _share(int(s["up"]), pairs)),
                stat_card("Went down", f"{int(s['down']):,}", _share(int(s["down"]), pairs)),
                stat_card(f"Moved {q.MOVE_KCAL}+ kcal", f"{int(s['moved']):,}", "Up or down, before our size rule."),
            ],
            className="m2m-cards",
        ),
    ]

    chains = q.chain_changes(conn)
    parts.append(heading("Average change per item, by chain", "\U0001F4CA"))
    if chains.empty:
        parts.append(empty_state(f"No chain has {q.MIN_PAIRED} or more comparable items.", "\U0001F4CA"))
    else:
        low = chains.head(CHAINS_SHOWN)
        high = chains.tail(CHAINS_SHOWN)
        shown = pd.concat([low, high]).drop_duplicates("restaurant_name")
        shown = shown.assign(label=[f"{n} ({int(i)} items)" for n, i in zip(shown["restaurant_name"], shown["items"])])
        height = chart_height(shown["label"])
        parts.append(chart(change_figure(shown, "label", "avg_delta", "Average change in kcal, 2017 to 2018", height=height), height))
        parts.append(
            caption(
                f"The {CHAINS_SHOWN} chains that fell most and the {CHAINS_SHOWN} that rose most, out of {len(chains)} "
                f"chains with at least {q.MIN_PAIRED} comparable items. The average covers every comparable item "
                "of the chain, not only the ones that moved."
            )
        )

    moves = q.biggest_moves(conn)
    parts.append(heading("The largest changes that are not a serving-size change", "\U0001F50E"))
    if moves.empty:
        parts.append(empty_state("Nothing to list.", "\U0001F50E"))
    else:
        parts.append(simple_table(moves, ["restaurant_name", "item_name", "kcal_2017", "kcal_2018", "delta"],
                                  {"kcal_2017", "kcal_2018", "delta"}))

    sizes = q.size_changes(conn)
    parts.append(
        html.Details(
            [
                html.Summary(f"The {removed:,} pairs our rule treats as a serving-size change"),
                html.P(
                    f"When the larger value is at least {q.SIZE_RATIO} times the smaller, we read it as a different "
                    "serving size and not a different dish: a whole pizza that became a slice, a slice that became a "
                    "whole cake. Left in, these would be the largest changes in the data and every one would be "
                    "misleading. This is our rule, not a fact in the source, so the list is here to be checked.",
                    className="m2m-caption",
                ),
                simple_table(sizes, ["restaurant_name", "item_name", "kcal_2017", "kcal_2018", "delta"],
                             {"kcal_2017", "kcal_2018", "delta"})
                if not sizes.empty
                else html.Div(),
            ],
            className="m2m-details",
        )
    )
    parts.append(
        html.P(
            [
                html.Strong("Four judgement calls, all ours. "),
                f"A pair is a probable serving-size change when one value is at least {q.SIZE_RATIO} times the "
                f"other ({removed:,} of {pairs:,} pairs, left out of the chain averages and the list above). "
                f"Moved means at least {q.MOVE_KCAL} kcal. A chain needs {q.MIN_PAIRED} comparable items to appear. "
                f"{q.EXCLUDED_CHAIN} is left out because its menu was surveyed very differently in the two years. "
                "Only meals with calories above zero in both years are compared. "
                "A change here is a change in the menu data, not a claim about what anyone ate.",
            ],
            className="m2m-note",
        )
    )
    return html.Div(parts)


# ---- Compare chains ---------------------------------------------------------------------


def compare_controls(conn) -> html.Div:
    defaults = q.default_activities(conn)
    if defaults.empty:
        return notice("The default activities are missing from the database, so chains cannot be compared.", "warning")
    names = {r["activity_code"]: _short(r["activity_code"], r["activity_description"]) for _, r in defaults.iterrows()}
    start = JOGGING_CODE if JOGGING_CODE in names else next(iter(names))
    return html.Div(
        [
            html.Div(
                field(
                    "Activity",
                    dcc.Dropdown(
                        id="compare-activity",
                        options=[{"label": n, "value": c} for c, n in names.items()],
                        value=start,
                        clearable=False,
                    ),
                    "compare-activity",
                ),
                className="m2m-row-1",
            ),
            dcc.Checklist(
                id="compare-all",
                options=[{"label": " Show all chains", "value": "all"}],
                value=[],
                className="m2m-check",
            ),
            dcc.Loading(
                html.Div(caption("Loading the chains\u2026"), id="compare-result"),
                type="dot", color=ACCENT,
            ),
        ]
    )


COMPARE_TOP = 10
HIGHLIGHT = ACCENT  # the chain picked in the Meal tab stands out in orange, in light and dark mode


def compare_result(conn, code: str, weight_kg: float, show_all: bool = False, highlight: str | None = None) -> html.Div:
    """Chains ranked by the minutes their median main dish costs. By default the 10 highest,
    plus the chain picked in the Meal tab when it is not among them, so the chart stays short;
    "Show all chains" lists every chain."""
    defaults = q.default_activities(conn)
    row = defaults[defaults["activity_code"] == code]
    if row.empty:
        return notice("Pick an activity to compare the chains.")
    met = float(row.iloc[0]["met_value"])
    name = _short(code, row.iloc[0]["activity_description"])

    chains = q.chain_medians(conn)
    if chains.empty:
        return empty_state("Not enough data to compare chains.", "\U0001F3C6")
    chains = chains.copy()
    chains["median_kcal"] = chains["median_kcal"].astype(float)
    chains["items"] = chains["items"].astype(float)
    chains["minutes"] = [round(minutes_needed(k, met, weight_kg)) for k in chains["median_kcal"]]
    ranked = chains.sort_values("minutes", ascending=False).reset_index(drop=True)
    ranked["rank"] = range(1, len(ranked) + 1)

    shown = ranked
    if not show_all:
        shown = ranked.head(COMPARE_TOP)
        if highlight and highlight not in set(shown["restaurant_name"]):
            shown = pd.concat([shown, ranked[ranked["restaurant_name"] == highlight]])
    labels = [
        f"{r['restaurant_name']} (#{r['rank']})" if r["rank"] > COMPARE_TOP and not show_all else r["restaurant_name"]
        for _, r in shown.iterrows()
    ]
    shown = shown.assign(chain_label=labels)
    colors = [HIGHLIGHT if c == highlight else MOVE for c in shown["restaurant_name"]]

    height = chart_height(shown["chain_label"], row=24, base=40)
    cols = ["restaurant_name", "median_kcal", "minutes"]
    numeric = {"median_kcal", "minutes"}
    title = (f"Median main dish, in minutes of {name.lower()}" if show_all
             else f"Top {COMPARE_TOP} chains: median main dish, in minutes of {name.lower()}")
    notes = []
    if highlight and highlight in set(ranked["restaurant_name"]):
        place = int(ranked.loc[ranked["restaurant_name"] == highlight, "rank"].iloc[0])
        notes.append(caption(f"{highlight}, the chain picked in the Meal tab, is in orange: number {place} of {len(ranked)}."))
    return html.Div(
        [
            heading(title, "\U0001F3C6"),
            chart(
                bar_figure(
                    shown,
                    "chain_label",
                    "minutes",
                    "Minutes",
                    height=height,
                    hover={"median_kcal": "Median kcal", "items": "Items"},
                    labels=[duration_text(m) for m in shown["minutes"]],
                    colors=colors,
                ),
                height,
            ),
            *notes,
            html.Div(
                [
                    html.Div([html.H4("Highest", className="m2m-h4"), simple_table(ranked.head(5), cols, numeric)]),
                    html.Div(
                        [
                            html.H4("Lowest", className="m2m-h4"),
                            simple_table(ranked.tail(5).iloc[::-1], cols, numeric),
                        ]
                    ),
                ],
                className="m2m-row-2",
            ),
            caption("Main dishes only (entrees, burgers, sandwiches, pizza), chains with at least 20 items, 2018."),
        ]
    )


# ---- Explore ----------------------------------------------------------------------------


def explore_controls(conn) -> html.Div:
    restaurants = ["All"] + q.list_restaurants(conn)["restaurant_name"].tolist()
    return html.Div(
        [
            html.Div(
                [
                    field(
                        "Activity",
                        dcc.Input(id="explore-term", type="text", value="jogging", debounce=True, className="m2m-input"),
                        "explore-term",
                    ),
                    field("Pick one", dcc.Dropdown(id="explore-code", options=[], value=None, clearable=False), "explore-code"),
                ],
                className="m2m-row-2",
            ),
            html.Div(
                [
                    html.Div(
                        [
                            html.Label("Time budget", htmlFor="explore-minutes", className="m2m-field-label"),
                            html.Div(id="explore-minutes-readout", className="m2m-readout"),
                            dcc.Slider(
                                id="explore-minutes",
                                min=5,
                                max=180,
                                step=5,
                                value=30,
                                marks={5: "5", 60: "60", 120: "120", 180: "180"},
                                updatemode="mouseup",
                            ),
                        ],
                        className="m2m-field",
                    ),
                    field("Restaurant", dcc.Dropdown(id="explore-restaurant", options=restaurants, value="All", clearable=False), "explore-restaurant"),
                ],
                className="m2m-row-2",
            ),
            html.Div(
                [
                    html.Div("Kind of food", className="m2m-field-label"),
                    dcc.RadioItems(
                        id="explore-category",
                        options=[{"label": "All", "value": "All"}] + [{"label": c, "value": c} for c in q.CATEGORIES],
                        value="All",
                        className="m2m-chip-row",
                        inputClassName="m2m-chip-input",
                        labelClassName="m2m-chip",
                    ),
                ],
                className="m2m-field",
            ),
            dcc.Loading(html.Div(caption("Loading meals\u2026"), id="explore-result"), type="dot", color=ACCENT),
        ]
    )


def explore_activity_options(conn, term: str):
    """The activities matching the search, as dropdown options, jogging first when present."""
    if not term or not term.strip():
        return [], None
    found = q.search_activities(conn, term.strip())
    if found.empty:
        return [], None
    options = [
        {"label": str(d), "value": str(c)} for c, d in zip(found["activity_code"], found["activity_description"])
    ]
    codes = [o["value"] for o in options]
    return options, (JOGGING_CODE if JOGGING_CODE in codes else codes[0])


def pick_card(row, minutes: float) -> html.Div:
    """One meal that fits the budget: chain, item, calories and the minutes it takes."""
    return html.Div(
        [
            html.Div(
                [html.Span(food_icon(row["item_name"], row.get("category_name")), className="m2m-pick-icon",
                           **{"aria-hidden": "true"}),
                 html.Span(row["restaurant_name"], className="m2m-card-label")],
                className="m2m-pick-head",
            ),
            html.Div(row["item_name"], className="m2m-pick-name"),
            html.Div(
                [
                    html.Span(f"{float(row['calories']):,.0f} kcal", className="m2m-tag"),
                    html.Span(row.get("category_name") or "", className="m2m-tag") if row.get("category_name") else None,
                    html.Span(f"{minutes_text(minutes)} min", className="m2m-tag m2m-tag-lead"),
                ],
                className="m2m-tags",
            ),
        ],
        className="m2m-card m2m-pick",
    )


def explore_result(conn, term: str, code, minutes: float, restaurant: str, weight_kg: float,
                   category: str = "All") -> html.Div:
    if not term or not term.strip():
        return notice("Type an activity to search, for example jogging or swimming.")
    found = q.search_activities(conn, term.strip())
    if found.empty:
        return notice("No activity found. Try another word.")
    if code is None:
        return html.Div()  # the activity list is still filling in
    row = found[found["activity_code"].astype(str) == str(code)]
    if row.empty:
        return notice("Pick one of the activities found.")
    met = float(row.iloc[0]["met_value"])
    ceiling = max_kcal_for_budget(met, weight_kg, minutes)

    parts: list = [
        html.Div(
            stat_card("Largest meal for this time", f"{ceiling:,.0f} kcal", "Same energy as your time budget of this activity.", "\u23F1\ufe0f", "move"),
            className="m2m-cards m2m-cards-one",
        )
    ]
    cat = None if category in (None, "", "All") else category
    if restaurant == "All":
        picks = q.budget_picks_per_chain(conn, ceiling, cat)
        if picks.empty:
            parts.append(empty_state("No menu item of this kind fits the budget. Try more minutes or another kind of food."))
            return html.Div(parts)
        parts.append(heading("One idea from each chain", "\U0001F4A1"))
        parts.append(html.Div(
            [pick_card(r, minutes_needed(float(r["calories"]), met, weight_kg)) for _, r in picks.iterrows()],
            className="m2m-picks",
        ))
        parts.append(caption("The largest meal of each chain that still fits your time budget. "
                             "Pick a restaurant above to see its whole list."))
        return html.Div(parts)

    items = q.items_within_budget(conn, ceiling, restaurant)
    if items.empty:
        parts.append(empty_state("No menu item fits this budget. Try more minutes or a livelier activity."))
        return html.Div(parts)

    items = items.copy()
    items["calories"] = items["calories"].astype(float)
    items["minutes"] = [round(minutes_needed(float(k), met, weight_kg)) for k in items["calories"]]
    parts.append(sortable_table(items[["restaurant_name", "item_name", "calories", "minutes"]], {"calories", "minutes"}))
    parts.append(caption("Closest to the budget first; up to 50 meals. Click a column heading to sort."))
    return html.Div(parts)


# ---- Data quality -----------------------------------------------------------------------


def quality_result(conn) -> html.Div:
    split = q.meal_split(conn)
    meals = int(split.loc[split["is_meal"].astype(bool), "items"].sum())
    non_meals = int(split.loc[~split["is_meal"].astype(bool), "items"].sum())
    rejects = q.rejects_by_reason(conn)
    cov = q.coverage_by_year(conn)
    pct_no_calories = pct_without_calories(
        int(cov["items"].sum()) if not cov.empty else 0,
        int(cov["with_calories"].sum()) if not cov.empty else 0,
    )
    zeros = int(cov["zero_calories"].sum()) if not cov.empty else 0

    cards = html.Div(
        [
            stat_card("Meals", f"{meals:,}", "Menu items the other tabs can use.", "\U0001F37D\ufe0f", "food"),
            stat_card("Non-meals", f"{non_meals:,}", "Add-ons, substitutions and items under 30 kcal.", "\U0001F9C2", "salt"),
            stat_card("Rejected rows", f"{int(rejects['rejected_rows'].sum()):,}", "Source rows the ETL refused, each kept with a reason.", "\U0001F6AB", "stop"),
            stat_card("No calorie value", f"{pct_no_calories:.1f}%", "Item-years where calories is NULL, never read as zero.", "\u2753", "ask"),
        ],
        className="m2m-cards",
    )

    parts: list = [cards, heading("Items with a calorie value above zero, by year", "\U0001F4C5")]
    if not cov.empty:
        yearly = cov.assign(year=cov["year"].astype(str)).sort_values("year")
        parts.append(
            chart(
                bar_figure(
                    yearly,
                    "year",
                    QUALITY_CHART_COLUMN,
                    "% of item-years with calories above zero",
                    height=40 * len(yearly) + 70,
                    fmt=".1f",
                ),
                40 * len(yearly) + 70,
            )
        )
    parts.append(
        caption(
            f"Above zero, not just present: {zeros:,} item-years record exactly 0 kcal. They have a "
            "value, so they are not part of the share without a calorie value, but every other tab "
            "requires calories > 0 and leaves them out."
        )
    )
    parts.append(heading("Rejected rows by reason", "\U0001F6AB"))
    parts.append(simple_table(rejects, list(rejects.columns), {"rejected_rows"}))
    parts.append(
        caption(
            "Nothing is dropped silently: every rejected row is kept in etl_rejects with a reason, "
            "and each ETL run checks that rows read equals rows loaded plus rows rejected."
        )
    )
    parts.append(dcc.Markdown(assumptions_markdown(pct_no_calories), className="m2m-markdown"))
    parts.append(
        html.P(
            [
                html.Strong("One chain cannot be compared across years. "),
                "Starbucks has 3,849 items in 2017 against 655 in 2018, which is a change in how the "
                "chain was surveyed, not a change to its menu. Every query that compares the two years "
                "leaves Starbucks out; the app itself shows 2018 only, so nothing on the other tabs "
                "depends on this.",
            ],
            className="m2m-note",
        )
    )
    return html.Div(parts)
