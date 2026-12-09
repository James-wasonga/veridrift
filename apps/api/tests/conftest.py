"""Shared fixtures: isolated SQLite database per test session, test-mode settings."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

API_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_ROOT))

os.environ["APP_ENV"] = "test"
os.environ.setdefault("LLM_PROVIDER", "none")
os.environ["REQUIRE_AUTH"] = "false"
os.environ["WORKER_THREADS"] = "0"  # tests drive execute_run directly


@pytest.fixture(scope="session")
def db_url(tmp_path_factory) -> str:
    path = tmp_path_factory.mktemp("db") / "test.db"
    url = f"sqlite:///{path.as_posix()}"
    os.environ["DATABASE_URL"] = url
    from app.config import get_settings

    get_settings.cache_clear()
    from app.db import reset_engine

    reset_engine(url)
    from app.bootstrap import run_migrations

    run_migrations(url)
    return url


@pytest.fixture(scope="session")
def client(db_url):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(scope="session")
def fixture_dataset(db_url):
    """Import the committed synthetic fixture once per test session."""
    from app.db import session_scope
    from app.routers.datasets import run_import

    with session_scope() as db:
        out = run_import(db, "fixture", actor="test")
    return out["dataset"]["id"]


@pytest.fixture()
def db(db_url):
    from app.db import session_factory

    s = session_factory()()
    try:
        yield s
    finally:
        s.rollback()
        s.close()
