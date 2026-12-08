"""LEGACY: only used to adopt databases created before Alembic (see app/migrate.py).

New schema changes go in Alembic migrations (migrations/versions/), not here.

Original notes - tiny schema upgrader for the MVP.

`create_all` makes new tables but won't add columns to tables that already
exist, so an existing jobpilot.db would break when new fields are added.
This adds any missing (nullable) columns. Swap for Alembic migrations later.
"""

from sqlalchemy import MetaData, inspect, text
from sqlalchemy.engine import Engine

from app.db import Base


def upgrade_schema(engine: Engine, metadata: MetaData | None = None) -> list[str]:
    """Create missing tables and add missing columns to match `metadata`."""
    metadata = metadata if metadata is not None else Base.metadata
    metadata.create_all(bind=engine)
    inspector = inspect(engine)
    added: list[str] = []

    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                col_type = column.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {col_type}'))
                added.append(f"{table.name}.{column.name}")
    return added
