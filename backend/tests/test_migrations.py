import shutil
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.db import Base
from alembic.script import ScriptDirectory

from app.migrate import BACKEND_DIR, BASELINE, alembic_config, baseline_metadata, run_migrations

HEAD = ScriptDirectory.from_config(alembic_config()).get_current_head()


def diffs(engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)


def version(engine):
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar()


def test_fresh_database_matches_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'new.db'}")
    assert run_migrations(engine) == "created"
    assert diffs(engine) == []  # migrations and models agree exactly
    assert version(engine) == HEAD
    assert run_migrations(engine) == "upgraded"  # second start is a no-op
    assert diffs(engine) == []


def test_adopts_a_v01_database_without_losing_data(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with engine.begin() as conn:  # roughly what JobPilot v0.1 created
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(320), name VARCHAR(200),"
                          " created_at DATETIME, encrypted_refresh_token TEXT, encrypted_access_token TEXT, token_expiry DATETIME)"))
        conn.execute(text("CREATE TABLE applications (id INTEGER PRIMARY KEY, user_id INTEGER, company VARCHAR(200),"
                          " role VARCHAR(200), status VARCHAR(30), last_activity DATETIME, created_at DATETIME)"))
        conn.execute(text("INSERT INTO users (id, email) VALUES (1, 'chris@example.com')"))
        conn.execute(text("INSERT INTO applications (user_id, company, role, status) VALUES (1, 'Canva', 'Grad', 'applied')"))

    assert run_migrations(engine) == "adopted"
    assert version(engine) == HEAD  # stamped at baseline, then later migrations applied
    missing = [d for d in diffs(engine) if d[0] in ("add_table", "add_column")]
    assert missing == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT company FROM applications")).scalar() == "Canva"
        assert conn.execute(text("SELECT email FROM users")).scalar() == "chris@example.com"
    assert run_migrations(engine) == "upgraded"


def test_adopts_a_current_pre_alembic_database(tmp_path):
    # What a v0.6 install looks like: the baseline tables, no alembic_version table.
    engine = create_engine(f"sqlite:///{tmp_path/'v06.db'}")
    baseline_metadata(alembic_config()).create_all(engine)
    assert "alembic_version" not in inspect(engine).get_table_names()
    assert run_migrations(engine) == "adopted"
    assert version(engine) == HEAD
    assert [d for d in diffs(engine) if d[0] in ("add_table", "add_column")] == []


def test_future_migration_applies_to_an_adopted_sqlite_db(tmp_path):
    """A later change (add + alter a column) must work on an adopted SQLite DB."""
    scripts = tmp_path / "migrations"
    shutil.copytree(BACKEND_DIR / "migrations", scripts, ignore=shutil.ignore_patterns("__pycache__"))
    (scripts / "versions" / "9999_example.py").write_text('''
import sqlalchemy as sa
from alembic import op

revision = "9999_example"
down_revision = "{head}"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("salary", sa.String(50), nullable=True))
        batch.alter_column("role", type_=sa.String(300))


def downgrade():
    with op.batch_alter_table("applications") as batch:
        batch.drop_column("salary")
'''.replace("{head}", HEAD))
    engine = create_engine(f"sqlite:///{tmp_path/'v06.db'}")
    baseline_metadata(alembic_config()).create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, created_at) VALUES (1, 'c@x.com', '2026-01-01')"))
        conn.execute(text("INSERT INTO applications (user_id, company, role, status, last_activity, created_at) "
                          "VALUES (1, 'Canva', 'Grad', 'applied', '2026-01-01', '2026-01-01')"))

    assert run_migrations(engine, script_location=scripts) == "adopted"
    assert version(engine) == "9999_example"
    cols = {c["name"]: c for c in inspect(engine).get_columns("applications")}
    assert "salary" in cols and cols["role"]["type"].length == 300
    with engine.connect() as conn:
        assert conn.execute(text("SELECT company FROM applications")).scalar() == "Canva"


def test_downgrade_and_upgrade_round_trip(tmp_path):
    from alembic import command

    from app.migrate import alembic_config

    engine = create_engine(f"sqlite:///{tmp_path/'rt.db'}")
    run_migrations(engine)
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, BASELINE)
    assert "llm_usage" not in inspect(engine).get_table_names()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    assert diffs(engine) == []


def test_v07_database_upgrades_to_head_keeping_data(tmp_path):
    """The usual path: a DB adopted by v0.7 (at the baseline) gets the new migrations."""
    from alembic import command

    engine = create_engine(f"sqlite:///{tmp_path/'v07.db'}")
    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, BASELINE)
        conn.execute(text("INSERT INTO users (id, email, created_at) VALUES (1, 'c@x.com', '2026-01-01')"))
        conn.execute(text("INSERT INTO emails (user_id, gmail_id, thread_id, sender, subject, snippet, category, "
                          "confidence, suspicious, created_at) VALUES (1, 'g', 't', 's', '', '', 'not_job', 0, 0, '2026-01-01')"))
    assert run_migrations(engine) == "upgraded"
    assert version(engine) == HEAD and diffs(engine) == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT prefilter_enabled FROM users")).scalar() == 1  # default applied
        assert conn.execute(text("SELECT prefiltered FROM emails")).scalar() == 0
