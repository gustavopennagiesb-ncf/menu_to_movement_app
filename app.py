"""Menu to Movement: how many minutes of exercise does a restaurant meal cost?

Layout only. SQL lives in queries.py, formulas in calc.py, presentation in ui.py."""

import logging
import re

import pandas as pd
import streamlit as st

import queries as q
import ui
from shared import (
    QUALITY_CHART_COLUMN,
    REFUSED_FLAG,
    ENGINE_KWARGS,
    STATEMENT_TIMEOUT_MS,
    apply_session_settings,
    limit_query_time,
    COLUMN_TITLES,
    DB_DOWN_MESSAGE,
    SECRETS_MISSING_MESSAGE,
    _SECRETS_MARKERS,
    _CONNECTION_MARKERS,
    _TIMEOUT_MARKERS,
    TIMEOUT_MESSAGE,
    DRIVER_MISSING_MESSAGE,
    _REDACTIONS,
    safe_error_text,
    available_driver,
    missing_module_name,
    _AUTH_MARKERS,
    AUTH_MESSAGE,
    _BLOCKED_MARKERS,
    BLOCKED_MESSAGE,
    is_blocked_after_failures,
    PASSWORD_IS_A_URL_MESSAGE,
    password_is_a_connection_string,
    settings_shape,
    is_auth_error,
    SHORT_NAMES,
    JOGGING_CODE,
    item_labels,
    assumptions_markdown,
    is_connection_error,
    is_query_timeout,
    is_missing_secrets,
    _short,
    _with_minutes,
)  # noqa: F401  (re-exported: tests and callers use app.<name>)
from calc import game_equivalent, max_kcal_for_budget, minutes_needed, pct_without_calories

log = logging.getLogger(__name__)

def guarded(label: str, render, *args) -> None:
    """Run one tab. A reader sees a message, never a traceback.

    Only the exception class name reaches the page: the message can carry the host,
    the user or the whole connection string, and those never go on a public page.
    The full error goes to the server log, where only the team can read it."""
    # Once the server has refused our credentials, every further attempt is the same
    # refusal, and the pooler blocks new connections after enough of them. Four tabs plus
    # a pool plus a reload is easily enough, so the first refusal stops the rest: a wrong
    # password should cost one attempt, not twenty.
    if st.session_state.get(REFUSED_FLAG):
        st.error(AUTH_MESSAGE)
        st.caption("Not retried, so the database does not start blocking new connections.")
        return

    try:
        render(*args)
    except Exception as exc:
        log.exception("tab %r failed", label)
        if is_auth_error(exc) or is_blocked_after_failures(exc):
            st.session_state[REFUSED_FLAG] = True
        if is_blocked_after_failures(exc):
            st.error(BLOCKED_MESSAGE)
            st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
        elif is_query_timeout(exc):
            st.error(TIMEOUT_MESSAGE)
            st.caption(f"Error type: {type(exc).__name__}.")
            st.button("Try again", key=f"retry-{label}")
        elif is_auth_error(exc):
            engine = getattr(args[0], "engine", None) if args else None
            if engine is not None and password_is_a_connection_string(engine):
                st.error(PASSWORD_IS_A_URL_MESSAGE)
            else:
                st.error(AUTH_MESSAGE)
            if engine is not None:
                st.caption(settings_shape(engine))
            st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
            st.button("Try again", key=f"retry-auth-{label}")
        elif is_connection_error(exc):
            st.error(DB_DOWN_MESSAGE)
            st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
            st.button("Try again", key=f"retry-{label}")
        else:
            st.error(f"{label} could not be loaded.")
            st.caption(
                "The other tabs may still work. "
                f"Error type: {type(exc).__name__}."
            )


def render_meal(conn, weight_kg: int) -> None:
    restaurants = q.list_restaurants(conn)["restaurant_name"].tolist()
    left, right = st.columns(2)
    restaurant = left.selectbox("Restaurant", restaurants)
    items = q.list_items(conn, restaurant)
    if items.empty:
        st.warning("No meals with calorie data for this restaurant in 2018.")
        return

    labels = item_labels(items)
    item_id = right.selectbox("Menu item", list(labels), format_func=lambda i: labels[i])
    row = items[items["menu_item_id"] == item_id].iloc[0]
    kcal = float(row["calories"])

    ui.hero(row["item_name"], kcal, restaurant)

    default_rows = q.default_activities(conn)
    if default_rows.empty:
        st.warning("The default activities are missing from the database, so no minutes can be shown.")
        return
    defaults = _with_minutes(default_rows, kcal, weight_kg)
    st.markdown("**Minutes of exercise needed to burn it**")
    cols = st.columns(len(defaults))
    for col, (_, a) in zip(cols, defaults.iterrows()):
        with col:
            ui.result_card(a["minutes_exact"], a["activity"])

    jog = defaults[defaults["activity_code"] == JOGGING_CODE]
    if not jog.empty:
        whole = int(jog.iloc[0]["minutes"])
        unit = "minute" if whole == 1 else "minutes"
        st.caption(f"Jogging for {whole} {unit} is " + game_equivalent(jog.iloc[0]["minutes"]) + ".")

    term = st.text_input("Add activities to the chart (for example: cycling, swimming)", "")
    chart = defaults
    terms = [t.strip() for t in term.split(",") if t.strip()]
    if terms:
        found = pd.concat(
            [q.search_activities(conn, t, limit=8) for t in terms], ignore_index=True
        ).drop_duplicates("activity_code")
        if found.empty:
            st.info("No activity found. Try another word.")
        else:
            chart = pd.concat([defaults, _with_minutes(found, kcal, weight_kg)], ignore_index=True)
            chart = chart.drop_duplicates("activity_code")
    ui.bars(
        chart[["activity", "minutes"]],
        "activity",
        "minutes",
        "Minutes",
        height=36 * len(chart) + 20,
    )
    st.caption("Gross estimate for a person of the weight chosen in the sidebar.")


def render_compare(conn, weight_kg: int) -> None:
    defaults = q.default_activities(conn)
    if defaults.empty:
        st.warning("The default activities are missing from the database, so chains cannot be compared.")
        return
    names = {r["activity_code"]: _short(r["activity_code"], r["activity_description"]) for _, r in defaults.iterrows()}
    code = st.selectbox("Activity", list(names), format_func=lambda c: names[c], index=list(names).index(JOGGING_CODE) if JOGGING_CODE in names else 0)
    met = float(defaults.loc[defaults["activity_code"] == code, "met_value"].iloc[0])

    chains = q.chain_medians(conn)
    if chains.empty:
        st.info("Not enough data to compare chains.")
        return
    chains = chains.copy()
    chains["median_kcal"] = chains["median_kcal"].astype(float)
    chains["minutes"] = [round(minutes_needed(k, met, weight_kg)) for k in chains["median_kcal"]]
    st.subheader(f"Median main dish, in minutes of {names[code].lower()}")
    ui.bars(
        chains[["restaurant_name", "minutes", "median_kcal", "items"]],
        "restaurant_name",
        "minutes",
        "Minutes",
        height=22 * len(chains) + 20,
    )
    top, bottom = st.columns(2)
    cols = ["restaurant_name", "median_kcal", "minutes"]
    top.markdown("**Highest**")
    top.dataframe(chains.head(5)[cols].rename(columns=COLUMN_TITLES), hide_index=True, width="stretch")
    bottom.markdown("**Lowest**")
    bottom.dataframe(
        chains.tail(5).iloc[::-1][cols].rename(columns=COLUMN_TITLES), hide_index=True, width="stretch"
    )
    st.caption("Main dishes only (entrees, burgers, sandwiches, pizza), chains with at least 20 items, 2018.")


def render_explore(conn, weight_kg: int) -> None:
    left, mid, right = st.columns(3)
    term = left.text_input("Activity", "jogging")
    if not term.strip():
        st.info("Type an activity to search, for example jogging or swimming.")
        return
    found = q.search_activities(conn, term.strip())
    if found.empty:
        st.info("No activity found. Try another word.")
        return
    labels = dict(zip(found["activity_code"], found["activity_description"]))
    codes = list(labels)
    start = codes.index(JOGGING_CODE) if JOGGING_CODE in codes else 0
    code = mid.selectbox("Pick one", codes, index=start, format_func=lambda c: labels[c])
    minutes = right.slider("Time budget (minutes)", 5, 180, 30)
    met = float(found.loc[found["activity_code"] == code, "met_value"].iloc[0])
    ceiling = max_kcal_for_budget(met, weight_kg, minutes)
    restaurants = ["All"] + q.list_restaurants(conn)["restaurant_name"].tolist()
    chosen = st.selectbox("Restaurant", restaurants)
    st.metric("Largest meal this budget can burn", f"{ceiling:,.0f} kcal", border=True)

    items = q.items_within_budget(conn, ceiling, None if chosen == "All" else chosen)
    if items.empty:
        st.info("No menu item fits this budget.")
        return
    items = items.copy()
    items["minutes"] = [round(minutes_needed(float(k), met, weight_kg)) for k in items["calories"]]
    st.dataframe(items.rename(columns=COLUMN_TITLES), hide_index=True, width="stretch")
    st.caption("Closest to the budget first; up to 50 meals.")


def render_quality(conn) -> None:
    split = q.meal_split(conn)
    meals = int(split.loc[split["is_meal"].astype(bool), "items"].sum())
    non_meals = int(split.loc[~split["is_meal"].astype(bool), "items"].sum())
    rejects = q.rejects_by_reason(conn)
    cov = q.coverage_by_year(conn)
    pct_no_calories = pct_without_calories(
        int(cov["items"].sum()) if not cov.empty else 0,
        int(cov["with_calories"].sum()) if not cov.empty else 0,
    )

    a, b, c, d = st.columns(4)
    a.metric("Meals", f"{meals:,}", border=True, help="Menu items the other tabs can use.")
    b.metric("Non-meals", f"{non_meals:,}", border=True, help="Add-ons, substitutions and items under 30 kcal.")
    c.metric("Rejected rows", f"{int(rejects['rejected_rows'].sum()):,}", border=True, help="Source rows the ETL refused, all kept in etl_rejects with a reason.")
    d.metric("No calorie value", f"{pct_no_calories:.1f}%", border=True, help="Item-years where calories is NULL. NULL is never read as zero.")

    st.subheader("Items with a calorie value above zero, by year")
    # Horizontal, and only as wide as it needs to be: two years drawn across the
    # full page turn into two slabs of colour that say less than the numbers do.
    ui.bars(
        cov.assign(year=cov["year"].astype(str))[["year", QUALITY_CHART_COLUMN, "items", "usable"]],
        "year",
        QUALITY_CHART_COLUMN,
        "% of item-years with calories above zero",
        height=110,
        number_format=".1f",
        sort="ascending",  # years read in order, not by size
    )
    zeros = int(cov["zero_calories"].sum()) if not cov.empty else 0
    st.caption(
        f"Above zero, not just present: {zeros:,} item-years record exactly 0 kcal. They have a "
        "value, so they are not part of the share without a calorie value, but every other tab "
        "requires `calories > 0` and leaves them out."
    )
    st.subheader("Rejected rows by reason")
    st.dataframe(rejects.rename(columns=COLUMN_TITLES), hide_index=True, width="stretch")
    st.caption(
        "Nothing is dropped silently: every rejected row is kept in `etl_rejects` with a reason, "
        "and each ETL run checks that rows read equals rows loaded plus rows rejected."
    )
    st.markdown(assumptions_markdown(pct_no_calories))
    st.markdown(
        "**One chain cannot be compared across years.** Starbucks has 3,849 items in 2017 "
        "against 655 in 2018, which is a change in how the chain was surveyed, not a change "
        "to its menu. Every query that compares the two years leaves Starbucks out; the app "
        "itself shows 2018 only, so nothing on the other tabs depends on this."
    )


def main(conn=None) -> None:
    st.set_page_config(
        page_title="Menu to Movement",
        page_icon=":material/directions_run:",
        layout="wide",
    )
    st.title("Menu to Movement", anchor=False)
    st.caption("What does a restaurant meal cost in exercise?")
    st.latex(r"minutes = \frac{kcal}{MET \times weight_{kg}} \times 60")

    if conn is None:
        try:
            kwargs = dict(ENGINE_KWARGS)
            driver = available_driver()
            if driver:
                # only when psycopg2 is missing, so a `driver` set in the Secrets panel
                # is left alone in every other case
                kwargs["driver"] = driver
            conn = st.connection("sql", **kwargs)
            limit_query_time(conn.engine)
        except Exception as exc:
            log.exception("could not open the database connection")
            module = missing_module_name(exc)
            if module:
                st.error(DRIVER_MISSING_MESSAGE)
                st.caption(f"The missing module is `{module}`.")
            elif is_missing_secrets(exc):
                st.error(SECRETS_MISSING_MESSAGE)
                st.caption(f"Error type: {type(exc).__name__}.")
            elif is_blocked_after_failures(exc):
                st.error(BLOCKED_MESSAGE)
                st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
            elif is_auth_error(exc):
                st.error(AUTH_MESSAGE)
                st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
            elif is_connection_error(exc):
                st.error(DB_DOWN_MESSAGE)
                st.caption(f"{type(exc).__name__}: {safe_error_text(exc)}")
            else:
                st.error("The app cannot reach its database.")
                st.caption(f"Error type: {type(exc).__name__}.")
            st.button("Try again")
            return

    with st.sidebar:
        st.subheader("Your body", anchor=False)
        weight_kg = st.slider("Weight (kg)", 40, 150, 70)
        st.caption("Every tab uses this weight.")

    meal, compare, explore, quality = st.tabs(["Meal", "Compare chains", "Explore", "Data quality"])
    with meal:
        guarded("Meal", render_meal, conn, weight_kg)
    with compare:
        guarded("Compare chains", render_compare, conn, weight_kg)
    with explore:
        guarded("Explore", render_explore, conn, weight_kg)
    with quality:
        guarded("Data quality", render_quality, conn)


if __name__ == "__main__":
    main()
