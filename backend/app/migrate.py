"""Bring the database schema up to date on startup (Alembic).

- New database: build it from the migrations.
- Database created before migrations existed (JobPilot <= v0.6): first add any
  columns it's missing with the old upgrader so it matches the baseline, then
  mark it as being at the baseline. No data is touched.
- Otherwise: apply any migrations that haven't run yet.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import Engine

from app.schema_upgrade import upgrade_schema

BACKEND_DIR = Path(__file__).resolve().parents[1]
BASELINE = "0001_baseline"
log = logging.getLogger("jobpilot.migrate")


def alembic_config(script_location: Path | None = None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(script_location or BACKEND_DIR / "migrations"))
    cfg.attributes["configure_logger"] = False  # keep the app's logging setup
    return cfg


def run_migrations(engine: Engine, *, script_location: Path | None = None) -> str:
    """Returns what happened: 'created', 'adopted' or 'upgraded'."""
    tables = set(inspect(engine).get_table_names())
    outcome = "upgraded"
    cfg = alembic_config(script_location)

    if "alembic_version" not in tables and "users" in tables:
        added = upgrade_schema(engine)
        log.info("Adopting existing database into migrations (added columns: %s)", ", ".join(added) or "none")
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.stamp(cfg, BASELINE)
        outcome = "adopted"
    elif "users" not in tables:
        outcome = "created"

    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    return outcome
