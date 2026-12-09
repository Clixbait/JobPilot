"""Runs against a real PostgreSQL database (like Neon in production).

Skipped unless TEST_POSTGRES_URL is set; CI starts a Postgres service for it:
    TEST_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/jobpilot pytest tests/test_postgres.py
"""

import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.config import Settings

URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set TEST_POSTGRES_URL to run against PostgreSQL")


@pytest.fixture(scope="module")
def engine():
    engine = create_engine(Settings(database_url=URL).database_url)  # same URL handling as production
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    yield engine
    engine.dispose()


def test_migrations_build_the_schema(engine):
    from app.migrate import run_migrations

    assert run_migrations(engine) == "created"
    assert run_migrations(engine) == "upgraded"  # second start: nothing to do
    cols = {c["name"]: c for c in inspect(engine).get_columns("users")}
    assert cols["is_demo"]["default"] == "false"
    assert str(cols["created_at"]["type"]).startswith("TIMESTAMP")


def test_app_queries_on_postgres(engine):
    from app.models import Application, Email, Event, LLMUsage, Resume, User
    from app.services import demo, insights, usage
    from app.services.accounts import delete_user_data
    from app.services.events import agenda, local_tz

    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as db:
        user = demo.create_demo_user(db)
        db.expire_all()
        user = db.get(User, user.id)
        assert user.created_at.tzinfo is not None  # times come back as UTC-aware
        assert db.get(Resume, user.id).data.startswith(b"%PDF")  # BYTEA round-trip

        assert any(i.kind == "interview" for i in agenda(db, user))
        data = insights.compute(db, user)
        assert data["total"] > 20 and data["reply_time"]["sample"] > 0
        assert usage.month_summary(db, user.id, local_tz())["calls"] >= 0

        old = demo.create_demo_user(db, now=datetime.now(timezone.utc) - timedelta(days=2))
        assert demo.cleanup(db) == 1 and db.get(User, old.id) is None

        delete_user_data(db, user)
        db.commit()
        for model in (Application, Email, Event, LLMUsage, Resume):
            assert db.query(model).count() == 0
