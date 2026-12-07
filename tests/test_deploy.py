"""The hosting file must not carry a secret, and must start the Dash app the way we tested it."""

import re
from pathlib import Path

RENDER = (Path(__file__).resolve().parent.parent / "render.yaml").read_text()


def test_the_three_private_database_values_are_asked_for_not_stored():
    for key in ("DB_HOST", "DB_USER", "DB_PASSWORD"):
        block = re.search(rf"- key: {key}\n(.*)\n", RENDER).group(1)
        assert "sync: false" in block and "value:" not in block


def test_no_connection_string_or_password_is_written_in_the_file():
    assert "postgresql://" not in RENDER and "postgres://" not in RENDER
    assert "supabase.com" not in RENDER and "supabase.co" not in RENDER
    assert not re.search(r"(?im)^\s*(password|pwd)\s*:", RENDER)


def test_it_installs_the_dash_requirements_and_serves_the_wsgi_app():
    assert "pip install -r requirements-dash.txt" in RENDER
    assert "gunicorn app_dash:server" in RENDER and "--bind 0.0.0.0:$PORT" in RENDER


def test_the_streamlit_requirements_file_is_untouched_by_dash():
    text = (Path(__file__).resolve().parent.parent / "requirements.txt").read_text()
    assert "dash" not in text.lower() and "gunicorn" not in text.lower()
