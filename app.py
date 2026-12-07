"""Menu to Movement: how many minutes of exercise does a restaurant meal cost?

Layout only. SQL lives in queries.py, formulas in calc.py, presentation in ui.py."""

import logging
import re

import pandas as pd
import streamlit as st

import queries as q
import ui
from calc import game_equivalent, max_kcal_for_budget, minutes_needed, pct_without_calories

log = logging.getLogger(__name__)

# Which coverage share the Data quality chart plots. `pct_with_calories` counts non-NULL
# values and would overstate what the app can use, because rows recorded as 0 kcal have a
# value and are still excluded everywhere by `calories > 0`.
QUALITY_CHART_COLUMN = "pct_usable"

# Set once the server has refused our credentials, so the other tabs stop trying.
REFUSED_FLAG = "_m2m_credentials_refused"

# psycopg2 has no connect timeout by default: it waits for as long as the operating system
# lets it for a host that never answers. On Streamlit Cloud that is a page that loads and
# never finishes, so the reader never sees the message below, which is worse than an error.
# `connect_timeout` makes the attempt give up in 10 seconds and raise OperationalError,
# which `is_connection_error` recognises. `pool_pre_ping` checks a pooled connection before
# reusing it, because the Supabase pooler drops idle connections and the app would otherwise
# hand out a dead one.
#
# Nothing here is a credential: these are engine settings, and they do not depend on what is
# in the Secrets panel.
ENGINE_KWARGS = {
    "connect_args": {"connect_timeout": 10},
    "pool_pre_ping": True,
}

# `connect_timeout` above only covers opening the socket. A pooler can accept the connection
# and then never answer the query, and to the reader that is the same page that never loads.
# A server-side statement_timeout turns it into an error a tab can report instead.
STATEMENT_TIMEOUT_MS = 20_000


def apply_session_settings(dbapi_conn) -> None:
    """Put a time limit on every query of one raw connection.

    Set per connection rather than through `options` in the connection string, because the
    Supabase transaction pooler rejects startup options: on port 6543 that would stop the
    app from connecting at all, and someone who picked the wrong port should get our
    message, not a second failure on top of it.

    Failing to set the limit must never take the app down. Without it the worst case is the
    slow page we already had, so the error goes to the server log and the app carries on.
    """
    try:
        cur = dbapi_conn.cursor()
        cur.execute(f"set statement_timeout = {STATEMENT_TIMEOUT_MS}")
        cur.close()
        dbapi_conn.commit()  # the event runs on the raw connection, outside any transaction
    except Exception:
        log.warning("could not set statement_timeout on a new connection", exc_info=True)


def limit_query_time(engine) -> None:
    """Apply `apply_session_settings` to every connection the pool opens from now on."""
    from sqlalchemy import event

    event.listen(engine, "connect", lambda dbapi_conn, _record: apply_session_settings(dbapi_conn))

# Column headings for the tables. The queries use database names, which are the right
# names in SQL and in the write-up; a reader of the app should not have to read them.
COLUMN_TITLES = {
    "restaurant_name": "Chain",
    "item_name": "Item",
    "calories": "Calories",
    "minutes": "Minutes",
    "median_kcal": "Median kcal",
    "items": "Items",
    "year": "Year",
    "reason": "Reason",
    "source_table": "Source table",
    "rejected_rows": "Rejected rows",
}

# Two causes look identical from here, so the message names both instead of asserting one.
# We spent an afternoon on the first explanation while the project was healthy all along and
# the host pointed at a pooler in another region.
DB_DOWN_MESSAGE = (
    "The database is not responding. Either the Supabase project is paused (the free plan "
    "pauses after a week without use) or the host is wrong. A pooler host carries its "
    "region, as in `aws-0-us-west-2.pooler.supabase.com`, and the one for another region "
    "accepts the connection and never answers."
)

# Shown when the app has no connection settings at all, which on Streamlit Community
# Cloud means the Secrets panel is empty or the section is misspelled. It names the fix,
# because the person who sees it is the one who can apply it. It leaks nothing: the
# values themselves live in the panel, never here.
SECRETS_MISSING_MESSAGE = (
    "The app has no database settings. In Streamlit Community Cloud open Manage app, "
    "then Settings, then Secrets, and paste the `[connections.sql]` block from "
    "`.streamlit/secrets.toml.example` filled in with the Supabase session pooler "
    "values. Save, then reboot the app. The section name is plural: `connections`."
)

_SECRETS_MARKERS = (
    "missing sql db connection configuration",
    "no secrets found",
    "secrets.toml",
)

# Words that mean "the database is unreachable", not "this query is wrong".
# The class name is matched too: SQLAlchemy raises OperationalError for a dropped connection.
_CONNECTION_MARKERS = (
    "operationalerror",
    "interfaceerror",
    "could not connect",
    "could not translate host name",
    "connection refused",
    "connection timed out",
    "timeout expired",
    "server closed the connection",
    "ssl connection has been closed",
    "terminating connection",
    "too many clients",
    "no route to host",
    "network is unreachable",
    "name or service not known",
)

# A query that ran too long and was cancelled by STATEMENT_TIMEOUT_MS. This has to be
# checked before _CONNECTION_MARKERS, which matches the OperationalError class name and
# would otherwise report a slow query as an unreachable database.
_TIMEOUT_MARKERS = (
    "querycanceled",
    "canceling statement",
    "statement timeout",
)

TIMEOUT_MESSAGE = (
    "The database took too long to answer, so the request was cancelled rather than left "
    "to hang. This usually means the Supabase project is waking up from its paused state; "
    "it is often fine on a second try."
)

DRIVER_MISSING_MESSAGE = (
    "The database driver is not installed on the server, so the app never got as far as "
    "trying to connect. This is a deployment problem, not a settings problem: the fix is in "
    "`requirements.txt`, not in the Secrets panel. PostgreSQL needs `psycopg2-binary`."
)


# Anything in a driver message that could be a credential or identify the server. The
# driver's own words are the most useful thing on the page when a connection fails, and
# hiding all of them has now sent us down two wrong paths; hiding only these keeps both.
_REDACTIONS = (
    (re.compile(r"postgres(?:ql)?://\S*"), "[connection string]"),
    # psycopg writes connection parameters as key=value, with no quotes and no host name
    # to recognise: `(user=postgres.someproject)`. The leak test caught this one.
    (
        re.compile(r"(?i)\b(user|username|password|host|hostaddr|dbname|database|port)=\S+"),
        r"\1=[hidden]",
    ),
    # The Supabase pooler names the user in prose: "tenant/user postgres.someproject not
    # found". This reached the live page once, so the role name itself is matched too,
    # wherever it appears: it is always `postgres.<project ref>` and never anything we
    # would want to show.
    (re.compile(r"(?i)\btenant/user\s+\S+"), "tenant/user [hidden]"),
    (re.compile(r"\bpostgres\.\w+"), "[user]"),
    (re.compile(r"\S+@\S+"), "[address]"),
    (re.compile(r"\b\S+\.(?:com|co|net|org|io|dev)\b"), "[host]"),
    (re.compile(r'"[^"]*"'), "[name]"),  # psycopg quotes the user and the database
)


def safe_error_text(exc: BaseException, limit: int = 300) -> str:
    """What the driver said, with the host, the user and anything like them taken out.

    "FATAL: Tenant or user not found" and "password authentication failed" name the fix
    straight away, and neither is a secret. The parts that are, a public page never shows.
    """
    text = " ".join(str(exc).split())
    for pattern, placeholder in _REDACTIONS:
        text = pattern.sub(placeholder, text)
    return text[:limit] + ("..." if len(text) > limit else "")


def available_driver():
    """The PostgreSQL driver that is actually installed, named as SQLAlchemy names it.

    `postgresql://` means psycopg2 to SQLAlchemy, and psycopg2-binary has no wheel for the
    newest Python releases, so on some build images it is the one package that fails to
    install while the rest succeed. requirements.txt asks for psycopg (version 3) as well;
    this returns "psycopg" when that is the one present, so the app connects anyway without
    anybody editing the Secrets panel.

    Returns None when psycopg2 is there, which leaves SQLAlchemy's own default alone, and
    also when neither is: that is the deployment problem DRIVER_MISSING_MESSAGE describes,
    and it should be reported as itself rather than hidden behind a second failure.
    """
    import importlib.util

    if importlib.util.find_spec("psycopg2") is not None:
        return None
    if importlib.util.find_spec("psycopg") is not None:
        return "psycopg"
    return None


def missing_module_name(exc: BaseException):
    """The module a ModuleNotFoundError is about, or None if that is not what went wrong.

    This one error message is safe to put on the page. Everywhere else we show only the
    exception class, because a driver error can carry the host, the user or the whole
    connection string; a missing module name is none of those, and hiding it turns a
    one-line fix into guesswork."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ModuleNotFoundError) and exc.name:
            return exc.name
        exc = exc.__cause__ or exc.__context__
    return None


# The server answered and refused us, which is a different fix from an unreachable server.
_AUTH_MARKERS = (
    "password authentication failed",
    "authentication failed",
    "no password supplied",
    "role \"",
    "tenant or user not found",
    "tenant/user",
)

AUTH_MESSAGE = (
    "The database refused the username or the password. The server itself answered, so the "
    "host and the port are right and only the credentials are wrong. In Supabase the "
    "username is `postgres.` followed by the project ref, and the password is the database "
    "password, which is not the account password and can be reset under Connect."
)


# The pooler stops accepting new connections after repeated failures. We tripped this
# ourselves: with a wrong password the app tried once per tab, per query and per reload.
_BLOCKED_MARKERS = ("ecircuitbreaker", "too many authentication failures", "temporarily blocked")

BLOCKED_MESSAGE = (
    "The database is temporarily refusing new connections, because too many attempts failed "
    "with the wrong credentials. Fix the username or the password first, then wait a few "
    "minutes: the block clears on its own, and until it does even correct credentials are "
    "turned away."
)


def is_blocked_after_failures(exc: BaseException) -> bool:
    """True when the server is turning us away for having failed too often just now."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = f"{exc}".lower()
        if any(marker in text for marker in _BLOCKED_MARKERS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


PASSWORD_IS_A_URL_MESSAGE = (
    "The `password` setting holds a whole connection string, not a password. Supabase shows "
    "`postgresql://user:password@host:5432/postgres`, and only the part between the colon "
    "after the username and the `@` goes in `password`. The database compares the whole "
    "string against the real password and refuses it, which reads as a wrong password."
)


def password_is_a_connection_string(engine) -> bool:
    """True when someone pasted the whole URI into `password`.

    It is an easy mistake and an invisible one: the settings look complete, the server
    answers, and the refusal reads exactly like a wrong password. It cost us an afternoon.
    """
    try:
        password = engine.url.password or ""
    except Exception:
        return False
    return password.startswith(("postgresql://", "postgres://")) or "@" in password


def settings_shape(engine) -> str:
    """What the app actually read, with no value in it: driver, and lengths.

    The same settings worked locally and were refused in the cloud, and three rounds of
    "they must be the same" did not settle it. A length is not a secret and it decides the
    question in one look: a password cut short by a paste has a different length from the
    one that works, and a different driver explains a difference the settings cannot.
    """
    try:
        url = engine.url
        user = url.username or ""
        password = url.password or ""
        return (
            f"Read from the settings: driver {url.drivername}, "
            f"username {len(user)} characters, password {len(password)} characters, "
            f"port {url.port}."
        )
    except Exception:
        log.warning("could not describe the engine settings", exc_info=True)
        return ""


def is_auth_error(exc: BaseException) -> bool:
    """True when the server answered and rejected the credentials.

    Asked before `is_connection_error`, which matches the OperationalError class name and
    would otherwise send the reader off to wake a project that is already awake."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = f"{exc}".lower()
        if any(marker in text for marker in _AUTH_MARKERS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


SHORT_NAMES = {
    "15605": "Competitive soccer",
    "15610": "Casual soccer",
    "12020": "Jogging",
    "17160": "Walking",
}
JOGGING_CODE = "12020"

def item_labels(items: pd.DataFrame) -> dict:
    """One label per menu item, unique even when two items share a name and a calorie value.

    MenuStat keeps items apart that differ only in something this app does not show (a
    size, a preparation), so two rows can produce the same label. Two identical options
    in a selector give the reader no way to know which one they picked, and no way to
    get back to the other, so a repeated label carries its item id.
    """
    base = {
        int(i): f"{n} ({c:,.0f} kcal)"
        for i, n, c in zip(items["menu_item_id"], items["item_name"], items["calories"])
    }
    repeated = {label for label in base.values() if list(base.values()).count(label) > 1}
    return {i: (f"{label}  ·  id {i}" if label in repeated else label) for i, label in base.items()}


def assumptions_markdown(pct_no_calories: float) -> str:
    """The assumptions shown under the Data quality tab.

    The share of items without a calorie value is passed in from a live query,
    never written here: it changes whenever the database is reloaded."""
    return f"""
**Assumptions**
- Gross estimate: resting energy is not subtracted (net would use 1.05 kcal/kg/h).
- MET values come from the 2024 Adult Compendium of Physical Activities (ages 19-59).
- Menu data comes from NYC DOHMH MenuStat (2017-2018); the app shows 2018.
- Items with no calorie value ({pct_no_calories:.1f}% of item-years) are hidden, never treated as zero.
- Add-ons, substitutions, upgrades and items under 30 kcal are excluded from meal views.
"""


def is_connection_error(exc: BaseException) -> bool:
    """True when `exc` means the database is unreachable, paused or dropped the connection.

    Walks the chain of causes, because SQLAlchemy wraps the driver's own error."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = f"{type(exc).__name__} {exc}".lower()
        if any(marker in text for marker in _CONNECTION_MARKERS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def is_query_timeout(exc: BaseException) -> bool:
    """True when the database cancelled the query for taking too long.

    Walks the chain of causes like `is_connection_error`, and must be asked first: the
    driver raises OperationalError for this too, and that class name alone reads as an
    unreachable database."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = f"{type(exc).__name__} {exc}".lower()
        if any(marker in text for marker in _TIMEOUT_MARKERS):
            return True
        exc = exc.__cause__ or exc.__context__
    return False


def is_missing_secrets(exc: BaseException) -> bool:
    """True when the app was never given connection settings, rather than failing to use them."""
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker in text for marker in _SECRETS_MARKERS)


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


def _short(code: str, description: str) -> str:
    # Searched activities keep their full description so each bar has its own label
    return SHORT_NAMES.get(str(code), str(description))


def _with_minutes(acts: pd.DataFrame, kcal: float, weight_kg: float) -> pd.DataFrame:
    """Adds two columns: `minutes` rounded, for the chart, and `minutes_exact`.

    The result cards take the exact value, so a meal that costs less than half a
    minute reads "<1" instead of being rounded down to "0"."""
    out = acts.copy()
    out["activity"] = [_short(c, d) for c, d in zip(out["activity_code"], out["activity_description"])]
    out["minutes_exact"] = [minutes_needed(kcal, float(m), weight_kg) for m in out["met_value"]]
    out["minutes"] = [round(m) for m in out["minutes_exact"]]
    return out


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
