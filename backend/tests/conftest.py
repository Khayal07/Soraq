import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, make_url, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _use_test_database() -> str:
    """Point the whole app at the test database, so tests can never touch real data.

    Environment variables win over .env, so this holds whatever the developer has configured.
    """
    url = get_settings().test_database_url
    if not url:
        raise RuntimeError("TEST_DATABASE_URL is not set, see .env.example")
    if not (make_url(url).database or "").endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test: tests wipe it")
    os.environ["DATABASE_URL"] = url
    os.environ["LLM_API_KEY"] = ""  # tests must never reach a real LLM
    get_settings.cache_clear()
    return url


TEST_DATABASE_URL = _use_test_database()


def _create_database_if_missing(url: str) -> None:
    target = make_url(url)
    admin = create_engine(target.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target.database}
        )
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{target.database}"'))
    admin.dispose()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(BACKEND_DIR / "alembic.ini")


@pytest.fixture(scope="session")
def engine(alembic_config: Config) -> Iterator[Engine]:
    _create_database_if_missing(TEST_DATABASE_URL)
    command.upgrade(alembic_config, "head")
    engine = get_engine()
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session on an empty places table."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE places RESTART IDENTITY"))
    with Session(engine) as session:
        yield session
