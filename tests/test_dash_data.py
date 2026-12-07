"""The Dash app's connection: where the settings come from, the cache, and the brake.

No PostgreSQL is needed. An in-memory SQLite database goes through the same SQLAlchemy and
pandas path as the real one, so the bound parameters and the result frame are real.
"""

import pandas as pd
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.pool import StaticPool

import dash_data
from shared import is_missing_secrets


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def sqlite_engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    pd.DataFrame({"name": ["Big Mac", "Whopper"], "kcal": [540, 660]}).to_sql("t", engine, index=False)
    return engine


def count_statements(engine):
    seen = []

    @event.listens_for(engine, "before_cursor_execute")
    def _count(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    return seen


# ---- settings -------------------------------------------------------------------------

ENV = {
    "DB_HOST": "pooler.example",
    "DB_PORT": "5432",
    "DB_USER": "postgres.someref",
    "DB_PASSWORD": "not-a-real-password",
    "DB_NAME": "postgres",
}


def test_settings_come_from_the_environment_first(tmp_path):
    secrets = tmp_path / "secrets.toml"
    secrets.write_text('[connections.sql]\nhost = "from-the-file"\n')
    got = dash_data.read_settings(ENV, secrets)
    assert got["host"] == "pooler.example"
    assert got["dialect"] == "postgresql"


def test_settings_fall_back_to_the_streamlit_secrets_file(tmp_path):
    secrets = tmp_path / "secrets.toml"
    secrets.write_text(
        '[connections.sql]\ndialect = "postgresql"\nhost = "h"\nport = 5432\n'
        'database = "postgres"\nusername = "u"\npassword = "p"\n'
    )
    got = dash_data.read_settings({}, secrets)
    assert got["host"] == "h" and got["port"] == 5432


def test_no_settings_anywhere_reads_as_missing_secrets(tmp_path):
    with pytest.raises(dash_data.SettingsMissing) as caught:
        dash_data.read_settings({}, tmp_path / "nothing.toml")
    assert is_missing_secrets(caught.value)


def test_a_half_filled_environment_names_what_is_missing_and_not_the_values():
    partial = dict(ENV)
    del partial["DB_PASSWORD"]
    with pytest.raises(RuntimeError) as caught:
        dash_data.read_settings(partial, None)
    assert "DB_PASSWORD" in str(caught.value)
    assert "pooler.example" not in str(caught.value)


def test_the_engine_is_built_from_separate_fields_and_the_password_is_not_in_its_repr():
    engine = dash_data.make_engine(
        {"dialect": "postgresql", "host": "h", "port": "5432", "database": "postgres",
         "username": "u", "password": "secret-value"}
    )
    assert engine.url.host == "h" and engine.url.port == 5432
    assert "secret-value" not in repr(engine)


# ---- query, cache, brake ---------------------------------------------------------------


def test_query_binds_parameters_and_returns_a_frame():
    conn = dash_data.SqlConnection(sqlite_engine())
    frame = conn.query("select name, kcal from t where kcal > :floor order by kcal", params={"floor": 600})
    assert frame["name"].tolist() == ["Whopper"]


def test_the_same_query_inside_its_ttl_does_not_reach_the_database_again():
    engine = sqlite_engine()
    seen = count_statements(engine)
    clock = Clock()
    conn = dash_data.SqlConnection(engine, clock=clock)

    sql = "select name from t where kcal > :k"
    conn.query(sql, params={"k": 1}, ttl=600)
    clock.now += 599
    conn.query(sql, params={"k": 1}, ttl=600)
    assert len(seen) == 1

    clock.now += 2  # past the ttl
    conn.query(sql, params={"k": 1}, ttl=600)
    assert len(seen) == 2


def test_different_parameters_are_different_cache_entries():
    engine = sqlite_engine()
    seen = count_statements(engine)
    conn = dash_data.SqlConnection(engine)
    conn.query("select name from t where kcal > :k", params={"k": 1}, ttl=600)
    conn.query("select name from t where kcal > :k", params={"k": 600}, ttl=600)
    assert len(seen) == 2


def test_a_caller_that_changes_its_frame_does_not_change_the_cached_one():
    conn = dash_data.SqlConnection(sqlite_engine())
    sql = "select name, kcal from t order by kcal"
    first = conn.query(sql, ttl=600)
    first.loc[0, "name"] = "CHANGED"
    assert conn.query(sql, ttl=600).loc[0, "name"] == "Big Mac"


class RefusingEngine:
    """Stands in for an engine whose server refuses the password."""

    def __init__(self):
        self.attempts = 0

    def connect(self):
        self.attempts += 1
        raise RuntimeError('FATAL: password authentication failed for user "x"')


def test_a_refusal_costs_one_attempt_not_one_per_query():
    engine = RefusingEngine()
    conn = dash_data.SqlConnection(engine)
    for _ in range(5):
        with pytest.raises(RuntimeError):
            conn.query("select 1")
    assert engine.attempts == 1


def test_reset_lets_the_next_query_try_again():
    engine = RefusingEngine()
    conn = dash_data.SqlConnection(engine)
    with pytest.raises(RuntimeError):
        conn.query("select 1")
    conn.reset()
    with pytest.raises(RuntimeError):
        conn.query("select 1")
    assert engine.attempts == 2


class DownEngine:
    def __init__(self):
        self.attempts = 0

    def connect(self):
        self.attempts += 1
        raise RuntimeError("could not connect to server: connection refused")


def test_an_unreachable_database_is_retried_because_it_may_come_back():
    engine = DownEngine()
    conn = dash_data.SqlConnection(engine)
    for _ in range(3):
        with pytest.raises(RuntimeError):
            conn.query("select 1")
    assert engine.attempts == 3
