"""Database migration runner helper."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from backend.core.config import PROJECT_ROOT


def run_migrations(database_url: str | None = None) -> None:
    """Apply Alembic migrations up to `head`."""
    alembic_ini = PROJECT_ROOT / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option(
        "script_location",
        str(Path(PROJECT_ROOT) / "backend" / "database" / "migrations"),
    )
    if database_url:
        cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")
