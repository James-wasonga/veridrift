"""Startup/shutdown hooks: apply migrations, start the durable job worker."""
from __future__ import annotations

import logging

from app.config import API_ROOT, get_settings

log = logging.getLogger("veridrift")


def run_migrations(url: str | None = None) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url or get_settings().database_url)
    command.upgrade(cfg, "head")


def on_startup() -> None:
    run_migrations()
    try:
        from services.worker import start_worker
    except ImportError:  # worker added in a later phase
        return
    start_worker()


def on_shutdown() -> None:
    try:
        from services.worker import stop_worker
    except ImportError:
        return
    stop_worker()
