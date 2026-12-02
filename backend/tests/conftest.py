import os

import psycopg
import pytest

from app import config
from app.services import artist_store


@pytest.fixture(scope="session")
def database_url():
    url = os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql://spotify:spotify@127.0.0.1:5432/spotify",
    ).strip()
    try:
        with psycopg.connect(url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        pytest.skip(f"Postgres is not reachable ({exc})")
    return url


@pytest.fixture
def store(database_url, monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", database_url)
    artist_store.reset_state()
    assert artist_store.init_schema() is True
    with artist_store.connection() as conn:
        conn.execute("TRUNCATE artists")
    yield database_url
    artist_store.reset_state()
