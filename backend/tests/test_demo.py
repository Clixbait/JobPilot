from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db import Base
from app.models import Application, Email, Event, LLMUsage, Resume, User


@pytest.fixture
def Session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'demo.db'}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


@pytest.fixture
def client(Session, monkeypatch):
    from app.db import get_db
    from app.main import app

    def _db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    monkeypatch.setattr("app.jobs.SessionLocal", Session)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_demo_data_fills_every_panel(Session):
    from app.services import demo, insights
    from app.services.events import agenda

    with Session() as db:
        user = demo.create_demo_user(db)
        apps = db.query(Application).filter_by(user_id=user.id).all()
        statuses = {a.status for a in apps}
        assert statuses == {"lead", "applied", "followed_up", "assessment", "interview", "offer", "rejected"}
        assert db.get(Resume, user.id) is not None
        assert user.encrypted_refresh_token is None  # the scheduler skips accounts without Gmail

        kinds = {i.kind for i in agenda(db, user)}
        assert {"interview", "assessment", "deadline", "send_draft"} <= kinds
        assert kinds & {"followup", "followup_batch"}

        data = insights.compute(db, user)
        assert data["total"] == len([a for a in apps if a.status != "lead"])
        assert sum(w["count"] for w in data["weekly"]) >= 20
        assert data["reply_time"]["sample"] >= 8
        fx = data["followup_effect"]
        assert fx["with_followup"]["response_rate"] > fx["without_followup"]["response_rate"]


def test_demo_sign_in_and_blocked_actions(client, Session):
    r = client.post("/auth/demo")
    assert r.status_code == 200
    me = client.get("/auth/me").json()
    assert me["is_demo"] is True and me["name"] == "Alex Chen"
    assert len(client.get("/applications").json()) > 20
    assert client.get("/insights").status_code == 200
    assert client.get("/upcoming").status_code == 200
    assert client.get("/settings").json()["has_resume"] is True

    # Moving cards and changing settings works...
    app_id = client.get("/applications").json()[0]["id"]
    assert client.patch(f"/applications/{app_id}", json={"status": "interview"}).status_code == 200
    assert client.patch("/settings", json={"followup_days": 5}).status_code == 200
    # ...anything needing Gmail, the AI or Hunter is refused.
    for path in ("/emails/sync", "/follow-ups/run", "/upcoming/rescan", "/settings/recheck-skipped",
                 f"/applications/{app_id}/follow-up"):
        r = client.post(path)
        assert r.status_code == 403 and r.json()["detail"] == "demo", path
    assert client.post("/settings/resume", files={"file": ("r.pdf", b"%PDF")}).status_code == 403
    assert client.post("/follow-ups/check").json() == {"moved": 0}

    # Each visitor gets their own copy.
    other = TestClient(client.app)
    other.post("/auth/demo")
    assert other.get("/auth/me").json()["id"] != me["id"]

    assert client.delete("/auth/me").json() == {"ok": True}
    assert client.get("/auth/me").status_code == 401


def test_demo_cleanup(Session, monkeypatch):
    from app.services import demo

    monkeypatch.setattr(get_settings(), "demo_max_accounts", 3)
    now = datetime.now(timezone.utc)
    with Session() as db:
        real = User(email="real@x.com"); db.add(db_real := real); db.commit()
        old = demo.create_demo_user(db, now=now - timedelta(hours=30))
        for i in range(3):
            demo.create_demo_user(db, now=now - timedelta(hours=3 - i))
        removed = demo.cleanup(db, now=now)
        # The expired one, plus the oldest so a new one fits under the cap of 3.
        assert removed == 2
        demo_ids = [u.id for u in db.query(User).filter_by(is_demo=True)]
        assert len(demo_ids) == 2 and old.id not in demo_ids
        assert db.get(User, db_real.id) is not None
        for model in (Application, Email, Event, LLMUsage, Resume):
            assert db.query(model).filter(model.user_id.notin_(demo_ids)).count() == 0
