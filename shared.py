"""Everything the two front ends share and that does not draw anything.

Connection settings, the messages for each way a database can fail, the checks that tell
those failures apart, and the small pure helpers for labels and minutes. It imports no web
framework, so the Streamlit app and the Dash app both use the same words and the same
rules, and a test of one tests the other.
"""

import logging
import re

import pandas as pd

from calc import minutes_needed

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
    "kcal_2017": "2017 kcal",
    "kcal_2018": "2018 kcal",
    "delta": "Change (kcal)",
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


def minutes_text(minutes: float) -> str:
    """Whole minutes, except that a real cost never reads as "0".

    Pass the unrounded value. Anything above zero that rounds to zero shows
    "<1", which includes exactly 0.5, since Python rounds that down to 0.
    """
    rounded = round(minutes)
    if minutes > 0 and rounded == 0:
        return "<1"
    return f"{rounded:,}"
