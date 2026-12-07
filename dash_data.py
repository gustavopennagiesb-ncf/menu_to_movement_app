"""The database connection for the Dash app.

`queries.py` was written against Streamlit's `st.connection("sql")`, which offers one
method it uses: `query(sql, params=..., ttl=...)`. This module offers the same method on a
plain SQLAlchemy engine, so every query, every test of a query and every fake connection
keeps working without a change.

Where the settings come from, in this order:

1. Environment variables, for a host that has no file system worth trusting:
   DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_NAME. Five separate fields, never one
   connection string: the settings screen of a host will not warn you that you pasted a
   whole URI into the password field, and that mistake cost us an afternoon once.
2. `.streamlit/secrets.toml`, the same file and the same `[connections.sql]` section the
   Streamlit app reads, so running this app locally needs nothing new.

Nothing here prints a credential. `read_settings` returns them and `make_engine` uses them;
no other function sees them.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from shared import (
    ENGINE_KWARGS,
    available_driver,
    is_auth_error,
    is_blocked_after_failures,
    limit_query_time,
)

try:  # Python 3.11 and later ship it; the older ones need the `tomli` package
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - depends on the interpreter
    import tomli as tomllib

log = logging.getLogger(__name__)

SECRETS_PATH = Path(__file__).parent / ".streamlit" / "secrets.toml"

ENV_NAMES = {
    "host": "DB_HOST",
    "port": "DB_PORT",
    "username": "DB_USER",
    "password": "DB_PASSWORD",
    "database": "DB_NAME",
}

# The Supabase free plan allows few connections in total, and the Streamlit app, a second
# worker and the SQL editor all share them. Three plus two spare is plenty for one reader
# at a time, and it leaves room for the rest.
POOL = {"pool_size": 3, "max_overflow": 2, "pool_recycle": 300}

MAX_CACHED = 256


class SettingsMissing(RuntimeError):
    """No connection settings anywhere. The wording matches `shared.is_missing_secrets`."""

    def __init__(self) -> None:
        super().__init__("Missing SQL DB connection configuration: no secrets found")


def read_settings(environ=None, secrets_path: Path = SECRETS_PATH) -> dict:
    """The five connection fields, from the environment first and the secrets file second."""
    environ = os.environ if environ is None else environ

    if environ.get(ENV_NAMES["host"]):
        found = {field: environ.get(name) for field, name in ENV_NAMES.items()}
        if not all(found.values()):
            missing = [ENV_NAMES[f] for f, v in found.items() if not v]
            raise RuntimeError(f"Missing SQL DB connection configuration: set {', '.join(missing)}")
        found["dialect"] = "postgresql"
        return found

    if Path(secrets_path).is_file():
        with open(secrets_path, "rb") as fh:
            section = tomllib.load(fh).get("connections", {}).get("sql")
        if section:
            return dict(section)

    raise SettingsMissing()


def make_engine(settings: dict):
    """A SQLAlchemy engine for those settings, with the app's timeouts and a small pool."""
    driver = available_driver()
    dialect = settings.get("dialect", "postgresql")
    url = URL.create(
        f"{dialect}+{driver}" if driver else dialect,
        username=settings["username"],
        password=settings["password"],
        host=settings["host"],
        port=int(settings["port"]),
        database=settings["database"],
    )
    engine = create_engine(url, **ENGINE_KWARGS, **POOL)
    limit_query_time(engine)
    return engine


class SqlConnection:
    """`query(sql, params, ttl)` on a SQLAlchemy engine, with a small cache and a brake.

    The cache is what `ttl` means in Streamlit: the same statement with the same parameters
    inside that many seconds is answered from memory.

    The brake: once the server has refused our credentials, or blocked us for trying too
    often, the next attempts would only be refused again, and the pooler blocks new
    connections after enough of them. So the first refusal is kept and raised again without
    going back to the database, until `reset()` clears it.
    """

    def __init__(self, engine, clock=time.monotonic) -> None:
        self.engine = engine
        self._clock = clock
        self._cache: dict = {}
        self._lock = threading.Lock()
        self._refused: BaseException | None = None

    def reset(self) -> None:
        """Forget a refusal, so the next query tries the database again."""
        with self._lock:
            self._refused = None

    def query(self, sql: str, params: dict | None = None, ttl: float | None = None) -> pd.DataFrame:
        key = (sql, repr(sorted((params or {}).items())))
        now = self._clock()

        with self._lock:
            if self._refused is not None:
                raise self._refused
            hit = self._cache.get(key)
            if hit and ttl and hit[0] > now:
                return hit[1].copy()

        try:
            with self.engine.connect() as raw:
                frame = pd.read_sql_query(text(sql), raw, params=params)
        except Exception as exc:
            if is_auth_error(exc) or is_blocked_after_failures(exc):
                with self._lock:
                    self._refused = exc
            raise

        if ttl and ttl > 0:
            with self._lock:
                if len(self._cache) >= MAX_CACHED:
                    oldest = min(self._cache, key=lambda k: self._cache[k][0])
                    del self._cache[oldest]
                self._cache[key] = (now + ttl, frame)
        return frame.copy()


def _write(self, sql: str, params: dict | None = None) -> list:
    """Run one INSERT/UPDATE in its own transaction and return the rows it RETURNs (if any).
    The cache is cleared, because a list read a moment ago may now be out of date. Credentials
    are refused the same way as for `query`."""
    with self._lock:
        if self._refused is not None:
            raise self._refused
    try:
        with self.engine.begin() as raw:
            result = raw.execute(text(sql), params or {})
            rows = [tuple(r) for r in result.fetchall()] if result.returns_rows else []
    except Exception as exc:
        if is_auth_error(exc) or is_blocked_after_failures(exc):
            with self._lock:
                self._refused = exc
        raise
    with self._lock:
        self._cache.clear()
    return rows


SqlConnection.write = _write

_conn: SqlConnection | None = None
_conn_lock = threading.Lock()


def get_conn() -> SqlConnection:
    """The one shared connection, built on first use.

    Not cached when it fails, so a fixed settings file or a corrected environment variable
    is picked up on the next page load without restarting the server."""
    global _conn
    with _conn_lock:
        if _conn is None:
            _conn = SqlConnection(make_engine(read_settings()))
        return _conn


def forget_conn() -> None:
    """Drop the shared connection (used by tests, and by a deliberate retry)."""
    global _conn
    with _conn_lock:
        _conn = None
