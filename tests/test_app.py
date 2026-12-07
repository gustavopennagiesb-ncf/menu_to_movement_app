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
    """Markdown and the headings, which Streamlit reports as their own elements."""
    parts = [m.value for m in at.markdown]
    for name in ("title", "header", "subheader"):
        parts += [h.value for h in getattr(at, name, [])]
    return " ".join(parts)


def cards(at):
    """{activity: minutes as shown}, so a test cannot confuse one activity with another.

    The result cards are the metrics whose value is written in minutes; the other
    tabs' metrics (kcal, counts, percentages) are not picked up by that rule."""
    activities = {"Competitive soccer", "Jogging", "Casual soccer", "Walking"}
    return {m.label: str(m.value) for m in at.metric if m.label in activities}


def test_four_tabs_in_order():
    at = run()
    assert [t.label for t in at.tabs] == ["Meal", "Compare chains", "Explore", "Data quality"]


def test_meal_tab_cards_and_hero():
    at = run()
    md = all_markdown(at)
    assert "Big Mac" in md
    # The hero names the chain, and a name with an apostrophe and an ampersand in it
    # goes through the widgets as itself: Streamlit escapes it, we no longer do.
    assert "BJ's Restaurant & Brewhouse" in " ".join(c.value for c in at.caption)
    chains = [s for s in at.selectbox if s.label == "Restaurant"][0].options
    assert "BJ's Restaurant & Brewhouse" in chains
    # Big Mac, 540 kcal, 70 kg, with the real MET values: the check in CLAUDE.md.
    # Each number is tied to its activity, because 66 belongs to casual soccer and
    # reading it as jogging is what put the wrong labels in the docs once before.
    assert cards(at) == {
        "Competitive soccer": "49",
        "Jogging": "62",
        "Casual soccer": "66",
        "Walking": "132",
    }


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
    # 540 kcal, 40 kg, jogging MET 7.5 = 108 minutes
    assert cards(at)["Jogging"] == "108"


def test_data_quality_tab_numbers():
    values = [m.value for m in run().metric]
    assert "35,816" in values and "2,021" in values
    assert "10,153" in values  # total rejected rows
    # 9,520 of 55,066 item-years have no calorie value
    assert "17.3%" in values


# The Secrets panel was empty on the first deploy and the app only said it could not
# reach its database. This is that exact path: st.connection itself raises, before any
# query, and the page must name the fix.
NO_SECRETS_SCRIPT = """
import streamlit as st
from streamlit.errors import StreamlitAPIException


def _no_settings(*args, **kwargs):
    raise StreamlitAPIException(
        "Missing SQL DB connection configuration. Did you forget to set this in "
        "`secrets.toml` or as kwargs to `st.connection`?"
    )


st.connection = _no_settings
import app
app.main()
"""


def test_missing_secrets_tells_the_maintainer_what_to_paste():
    at = AppTest.from_string(NO_SECRETS_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    errors = " ".join(e.value for e in at.error)
    assert "[connections.sql]" in errors
    assert "Secrets" in errors
    assert "cannot reach its database" not in errors


# A page that loads forever is worse than an error page: the reader waits and learns
# nothing. psycopg2 has no connect timeout of its own, so the app has to set one.
RECORD_KWARGS_SCRIPT = """
import streamlit as st

CALLS = []


def _record(name, **kwargs):
    CALLS.append(kwargs)
    raise RuntimeError("stop here, the engine settings are what this test reads")


st.connection = _record
import app
app.main()
st.text(repr(CALLS))
"""


def test_the_connection_gives_up_instead_of_loading_for_ever():
    at = AppTest.from_string(RECORD_KWARGS_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    recorded = " ".join(t.value for t in at.text)
    assert "connect_timeout" in recorded, recorded
    assert "pool_pre_ping" in recorded, recorded
    # and the timeout is short enough that a reader waits seconds, not minutes
    assert app_connect_timeout() <= 15


def app_connect_timeout() -> int:
    import app

    return int(app.ENGINE_KWARGS["connect_args"]["connect_timeout"])


# The first deploy that got past the Secrets failed with ModuleNotFoundError, and the page
# said only "The app cannot reach its database", which points at the database and at the
# Secrets panel: both wrong. The driver was missing on the server.
NO_DRIVER_SCRIPT = """
import streamlit as st


def _no_driver(*args, **kwargs):
    raise ModuleNotFoundError("No module named 'psycopg2'", name="psycopg2")


st.connection = _no_driver
import app
app.main()
"""


def test_a_missing_driver_names_the_module_and_blames_the_right_file():
    at = AppTest.from_string(NO_DRIVER_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    errors = " ".join(e.value for e in at.error)
    captions = " ".join(c.value for c in at.caption)
    assert "requirements.txt" in errors
    assert "psycopg2" in captions
    # it must not send the reader off to paste settings, or blame the network
    assert "[connections.sql]" not in errors
    assert "not responding" not in errors


def test_the_app_falls_back_to_the_other_driver_when_psycopg2_is_absent(monkeypatch):
    # psycopg2-binary is the one package that fails to install on a Python version with
    # no wheel for it, so the app must be able to use psycopg 3 instead without anybody
    # editing the Secrets panel
    import importlib.util

    import app

    def only(available):
        # a stand-in spec, because psycopg 3 need not be installed to run the tests
        return lambda name, *a, **k: object() if name in available else None

    monkeypatch.setattr(importlib.util, "find_spec", only({"psycopg2", "psycopg"}))
    assert app.available_driver() is None  # psycopg2 present: leave SQLAlchemy's default

    monkeypatch.setattr(importlib.util, "find_spec", only({"psycopg"}))
    assert app.available_driver() == "psycopg"

    monkeypatch.setattr(importlib.util, "find_spec", only(set()))
    # neither one: that is the deployment problem, reported as itself
    assert app.available_driver() is None


def test_missing_module_name_finds_the_module_through_a_wrapper():
    import app

    inner = ModuleNotFoundError("No module named 'psycopg2'", name="psycopg2")
    outer = RuntimeError("could not create the engine")
    outer.__cause__ = inner
    assert app.missing_module_name(outer) == "psycopg2"
    assert app.missing_module_name(Exception("could not translate host name")) is None


def test_is_missing_secrets_is_not_confused_with_a_paused_database():
    import app

    assert app.is_missing_secrets(Exception("Missing SQL DB connection configuration"))
    assert not app.is_missing_secrets(Exception("could not translate host name"))
    assert not app.is_connection_error(Exception("Missing SQL DB connection configuration"))


def test_no_deprecation_warning_is_shown_to_the_reader():
    # st.plotly_chart has no `width` argument in Streamlit 1.50: anything extra goes
    # to Plotly and prints a yellow box above the chart, in the app itself
    warnings = " ".join(w.value for w in run().warning)
    assert "deprecated" not in warnings.lower(), warnings


def test_the_share_without_calories_comes_from_the_query():
    # the same app against different coverage must report the different share
    script = """
import app
from tests.fakes import OtherCoverageConn
app.main(OtherCoverageConn())
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    assert "30.0%" in [m.value for m in at.metric]
    text = all_text(at)
    assert "30.0% of item-years" in text
    # the old hard-coded figure must be gone (the year range still holds "17")
    assert "about 17%" not in text and "17.3%" not in text


def test_items_that_differ_in_nothing_the_app_shows_still_get_apart_labels():
    import pandas as pd

    import app

    same = pd.DataFrame(
        {"menu_item_id": [7, 9], "item_name": ["Onion Rings", "Onion Rings"], "calories": [410.0, 410.0]}
    )
    labels = app.item_labels(same)
    assert len(set(labels.values())) == 2
    assert all("id" in label for label in labels.values())

    # an item whose label is already unique is left alone: no id clutter
    apart = pd.DataFrame(
        {"menu_item_id": [1, 2], "item_name": ["Big Mac", "Big Mac"], "calories": [540.0, 560.0]}
    )
    assert app.item_labels(apart) == {1: "Big Mac (540 kcal)", 2: "Big Mac (560 kcal)"}


def test_the_selector_shows_both_of_two_identical_items():
    script = """
import app
from tests.fakes import SameLabelConn
app.main(SameLabelConn())
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    item_select = [s for s in at.selectbox if s.label == "Menu item"][0]
    assert len(item_select.options) == 2
    assert len(set(item_select.options)) == 2


def test_tables_do_not_show_database_column_names():
    at = run()
    headings = set()
    for frame in at.dataframe:
        headings.update(frame.value.columns)
    assert headings
    assert not {"restaurant_name", "item_name", "median_kcal", "rejected_rows"} & headings
    assert "Chain" in headings


def test_the_quality_tab_names_the_starbucks_limitation():
    text = all_text(run())
    assert "Starbucks" in text
    assert "3,849" in text and "655" in text


def test_zero_calorie_rows_are_not_counted_as_usable():
    # count(calories) counts non-NULL, so a row recorded as 0 kcal is "with a calorie
    # value" but is excluded by every meal view, which requires calories > 0. The chart
    # must show the usable share, and the 0 kcal rows must be counted somewhere.
    script = """
import app
from tests.fakes import ZeroCalorieConn
app.main(ZeroCalorieConn())
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    text = all_text(at)
    assert "100 item-years" in text  # 50 + 50 rows recorded as 0 kcal
    assert "above zero" in text.lower()  # the page says which share it is showing
    # the headline metric is still the NULL share, which is 0% for this connection
    assert "0.0%" in [m.value for m in at.metric]


def test_the_quality_chart_plots_the_usable_share():
    # AppTest cannot read a Plotly figure, so this checks the column the chart is given
    import app

    assert app.QUALITY_CHART_COLUMN == "pct_usable"


def test_explore_ceiling_and_results():
    at = run()
    values = [m.value for m in at.metric]
    # jogging MET 7.5, 70 kg, 30 minutes -> 262.5 kcal ceiling
    assert "262 kcal" in values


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
    # jogging MET 7.5, 70 kg, 30 minutes -> 262 kcal (the stroller row would give 402)
    assert "262 kcal" in [m.value for m in at.metric]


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


# ===== a meal so small that it costs less than a minute =====

TINY_SCRIPT = """
import app
from tests.fakes import TinyMealConn
app.main(TinyMealConn())
"""


def test_a_tiny_meal_shows_less_than_one_minute_not_zero():
    at = AppTest.from_string(TINY_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    at.sidebar.slider[0].set_value(150).run()
    assert not at.exception, [e.value for e in at.exception]
    # 10 kcal, 150 kg, competitive soccer (MET 10) = 0.4 minutes
    assert cards(at)["Competitive soccer"] == "<1"
    assert "0" not in cards(at).values()


def test_the_caption_says_one_minute_not_one_minutes():
    at = AppTest.from_string(TINY_SCRIPT, default_timeout=30).run()
    # 10 kcal, 70 kg, jogging MET 7 = 0.86 minutes, which rounds to 1
    captions = " ".join(c.value for c in at.caption)
    assert "for 1 minute is" in captions
    assert "1 minutes" not in captions


def test_the_caption_still_says_minutes_in_the_plural():
    captions = " ".join(c.value for c in run().caption)
    assert "for 62 minutes is" in captions


def test_the_chart_still_gets_whole_minutes():
    import pandas as pd

    import app

    acts = pd.DataFrame(
        {
            "activity_code": ["15605"],
            "activity_description": ["soccer, competitive"],
            "met_value": [10.0],
        }
    )
    out = app._with_minutes(acts, 10, 150)
    assert out["minutes"].iloc[0] == 0  # rounded, for the bar chart and its label
    assert 0 < out["minutes_exact"].iloc[0] < 0.5  # unrounded, for the result card


# ===== the database is unreachable (Supabase free plan pauses after a week idle) =====

DOWN_SCRIPT = """
import app
from tests.fakes import DownConn
app.main(DownConn())
"""

QUERY_ERROR_SCRIPT = """
import app
from tests.fakes import SlowQueryErrorConn
app.main(SlowQueryErrorConn())
"""


def all_text(at):
    """Every piece of text the page shows, so a test can prove something is absent."""
    parts = []
    for name in ("markdown", "title", "header", "subheader", "caption", "text", "code",
                 "error", "warning", "info", "success", "metric"):
        for element in getattr(at, name, []):
            parts.append(str(element.value))
    return " ".join(parts)


def run_down():
    at = AppTest.from_string(DOWN_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def test_paused_database_shows_a_message_instead_of_a_traceback():
    at = run_down()
    assert any("database is not responding" in e.value for e in at.error)
    # the four tabs still render, so the page is usable and says what is wrong
    assert [t.label for t in at.tabs] == ["Meal", "Compare chains", "Explore", "Data quality"]


def test_every_tab_reports_the_paused_database():
    # one message per tab: whichever tab the reader opens, it explains itself
    assert len(run_down().error) == 4


def test_paused_database_never_shows_the_host_or_the_user():
    from tests.fakes import FAKE_HOST, FAKE_USER

    text = all_text(run_down())
    assert FAKE_HOST not in text
    assert FAKE_USER not in text
    # Nothing from the exception at all: "pausedproject" is the part of the fake host and
    # the fake user that only the error text carries. We check that rather than the whole
    # domain, because our own message names a generic pooler host on purpose, to show what
    # a host of the right region looks like.
    assert "pausedproject" not in text


def test_paused_database_names_the_exception_type_for_the_team():
    assert "OperationalError" in all_text(run_down())


def test_the_driver_message_is_shown_with_the_credentials_taken_out():
    # Showing only the exception class twice sent us to the wrong cause: the driver's own
    # first line ("Tenant or user not found") names the fix. What it must never carry is
    # the host, the user or a connection string.
    import app

    real = (
        'connection to server at "aws-0-us-west-2.pooler.supabase.com" (1.2.3.4), '
        'port 5432 failed: FATAL: password authentication failed for user "postgres.abcdef"'
    )
    safe = app.safe_error_text(Exception(real))
    assert "password authentication failed" in safe
    assert "pooler.supabase.com" not in safe
    assert "abcdef" not in safe

    tenant = app.safe_error_text(Exception("FATAL: Tenant or user not found"))
    assert tenant == "FATAL: Tenant or user not found"

    url = app.safe_error_text(Exception("could not parse postgresql://u:p@h.com:5432/db"))
    assert "p@h.com" not in url and ":p@" not in url

    # psycopg also writes parameters as key=value, with nothing in them to recognise
    params = app.safe_error_text(Exception("connection failed (user=postgres.someproject)"))
    assert "someproject" not in params
    assert "connection failed" in params

    # and the Supabase pooler names the user in prose. This one reached the live page.
    pooler = app.safe_error_text(
        Exception("FATAL: (ENOTFOUND) tenant/user postgres.someproject not found")
    )
    assert "someproject" not in pooler
    assert "not found" in pooler  # the part that says what to fix survives


def test_a_long_driver_message_is_cut_short():
    import app

    assert len(app.safe_error_text(Exception("x " * 500))) <= 303


def test_a_query_error_that_is_not_the_network_shows_its_own_message():
    at = AppTest.from_string(QUERY_ERROR_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("could not be loaded" in e.value for e in at.error)
    assert not any("database is not responding" in e.value for e in at.error)
    # the tabs that do work still show their numbers
    assert "Big Mac" in all_text(at)


# ===== a query that connects and then never answers =====


class FakeCursor:
    def __init__(self, store, fail=False):
        self.store = store
        self.fail = fail

    def execute(self, sql):
        if self.fail:
            raise RuntimeError("this pooler does not allow it")
        self.store.append(sql)

    def close(self):
        pass


class FakeRawConn:
    """Stands in for the psycopg2 connection the pool hands to the connect event."""

    def __init__(self, fail=False):
        self.executed = []
        self.commits = 0
        self.fail = fail

    def cursor(self):
        return FakeCursor(self.executed, self.fail)

    def commit(self):
        self.commits += 1


def test_every_new_connection_gets_a_query_time_limit():
    import app

    raw = FakeRawConn()
    app.apply_session_settings(raw)
    assert raw.executed == [f"set statement_timeout = {app.STATEMENT_TIMEOUT_MS}"]
    assert raw.commits == 1  # the event runs outside a transaction, so it has to commit


def test_a_pooler_that_refuses_the_time_limit_does_not_break_the_app():
    # without the limit the worst case is the slow page we already had, which is not
    # a reason to take the app down
    import app

    app.apply_session_settings(FakeRawConn(fail=True))


def test_a_cancelled_query_is_not_reported_as_an_unreachable_database():
    import app

    cancelled = Exception("canceling statement due to statement timeout")
    assert app.is_query_timeout(cancelled)
    # This is why the order matters: the driver raises OperationalError for a cancelled
    # query too, and _CONNECTION_MARKERS matches that class name, so asking
    # is_connection_error first would report every slow query as a database that is down.
    from sqlalchemy.exc import OperationalError

    wrapped = OperationalError("select 1", {}, cancelled)
    assert app.is_connection_error(wrapped)
    assert app.is_query_timeout(wrapped)
    assert not app.is_query_timeout(Exception("could not translate host name"))
    assert not app.is_query_timeout(Exception("Missing SQL DB connection configuration"))


TIMEOUT_SCRIPT = """
import app
from tests.fakes import QueryTimeoutConn
app.main(QueryTimeoutConn())
"""


def test_a_cancelled_query_says_so_instead_of_blaming_the_network():
    at = AppTest.from_string(TIMEOUT_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    errors = " ".join(e.value for e in at.error)
    assert "took too long" in errors
    assert "not responding" not in errors


# ===== the server answered and refused the credentials =====

BAD_PASSWORD_SCRIPT = """
import app
from tests.fakes import BadPasswordConn
app.main(BadPasswordConn())
"""


def test_refused_credentials_are_not_reported_as_an_unreachable_database():
    # the server answering is the whole point: the host and the port are right, and
    # telling the reader to go wake the project sends them to the wrong place
    at = AppTest.from_string(BAD_PASSWORD_SCRIPT, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    errors = " ".join(e.value for e in at.error)
    assert "refused the username or the password" in errors
    assert "paused" not in errors
    # and it still never shows who was refused
    from tests.fakes import FAKE_HOST, FAKE_USER

    text = all_text(at)
    assert FAKE_HOST not in text and FAKE_USER not in text and "pausedproject" not in text


def test_a_refusal_is_not_retried_by_the_other_tabs():
    # We tripped the pooler's circuit breaker ourselves: with a wrong password the app
    # tried once per tab, per query and per reload, and the server then blocked new
    # connections even for correct credentials. One refusal must cost one attempt.
    script = """
import app
from tests.fakes import CountingBadPasswordConn
conn = CountingBadPasswordConn()
app.main(conn)
import streamlit as st
st.text(f"attempts={conn.attempts}")
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    attempts = int(" ".join(t.value for t in at.text).split("attempts=")[1])
    assert attempts == 1, f"the app tried {attempts} times after being refused once"
    # every tab still explains itself
    assert sum("refused the username or the password" in e.value for e in at.error) == 4


def test_a_blocked_pooler_says_to_wait_as_well_as_to_fix():
    import app

    blocked = Exception(
        "FATAL: (ECIRCUITBREAKER) too many authentication failures, new connections "
        "are temporarily blocked"
    )
    assert app.is_blocked_after_failures(blocked)
    assert not app.is_blocked_after_failures(Exception("password authentication failed"))
    assert "wait a few minutes" in app.BLOCKED_MESSAGE


def test_a_connection_string_in_the_password_field_is_recognised():
    # The settings look complete, the server answers, and the refusal reads exactly like a
    # wrong password. This cost an afternoon, so the app names it.
    import app
    from sqlalchemy.engine import URL, create_engine

    def engine_with(password):
        return create_engine(
            URL.create(
                "postgresql+psycopg2",
                username="postgres.x",
                password=password,
                host="h.example",
                port=5432,
                database="postgres",
            )
        )

    whole_uri = "postgresql://postgres.x:s3cret@aws-1-us-west-2.pooler.supabase.com:5432/postgres"
    assert app.password_is_a_connection_string(engine_with(whole_uri))
    assert not app.password_is_a_connection_string(engine_with("an0rdinaryPassword"))
    assert "only the part between the colon" in app.PASSWORD_IS_A_URL_MESSAGE


def test_settings_shape_describes_without_revealing():
    import app
    from sqlalchemy.engine import URL, create_engine

    engine = create_engine(
        URL.create(
            "postgresql+psycopg2",
            username="postgres.someproject",
            password="a" * 109,
            host="aws-1-us-west-2.pooler.supabase.com",
            port=5432,
            database="postgres",
        )
    )
    shape = app.settings_shape(engine)
    assert "password 109 characters" in shape
    assert "psycopg2" in shape
    assert "5432" in shape
    # the values themselves are never in it
    assert "a" * 20 not in shape
    assert "someproject" not in shape
    assert "pooler.supabase.com" not in shape


def test_is_auth_error_tells_a_refusal_from_an_unreachable_server():
    import app

    for message in (
        'password authentication failed for user "postgres.x"',
        "FATAL: (ENOTFOUND) tenant/user postgres.x not found",
        "no password supplied",
    ):
        assert app.is_auth_error(Exception(message)), message
    assert not app.is_auth_error(Exception("could not translate host name"))
    assert not app.is_auth_error(Exception("connection refused"))


def test_is_connection_error_recognises_a_paused_or_unreachable_database():
    import app

    for message in (
        'could not translate host name "db.x.supabase.co" to address',
        "connection refused",
        "server closed the connection unexpectedly",
        "connection timed out",
        "could not connect to server",
        "SSL connection has been closed unexpectedly",
    ):
        assert app.is_connection_error(Exception(message)), message


def test_is_connection_error_says_no_to_an_ordinary_bug():
    import app

    assert not app.is_connection_error(ValueError("division by zero"))
    assert not app.is_connection_error(KeyError("calories"))


def test_is_connection_error_looks_at_the_cause_too():
    import app

    inner = Exception("connection refused")
    outer = RuntimeError("query failed")
    outer.__cause__ = inner
    assert app.is_connection_error(outer)
