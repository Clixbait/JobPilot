from datetime import datetime, timezone

import pytest
from cryptography.fernet import Fernet
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings, get_settings
from app.db import Base
from app.models import Application, Email, Event, LLMUsage, Resume, User


def test_database_url_normalised_for_neon():
    s = Settings(database_url="postgresql://u:p@ep-x.ap-southeast-2.aws.neon.tech/neondb?sslmode=require")
    assert s.database_url.startswith("postgresql+psycopg://u:p@ep-x")
    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"
    assert Settings(database_url="sqlite:///./x.db").database_url == "sqlite:///./x.db"


def test_allowed_emails():
    assert Settings(allowed_emails=" A@x.com, b@y.com ,").allowed_email_set == {"a@x.com", "b@y.com"}
    assert Settings(allowed_emails="").allowed_email_set == set()


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'p.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    yield session
    session.close()


def test_resume_stored_in_db_and_legacy_file_imported(db, tmp_path, monkeypatch):
    from app.services import documents

    monkeypatch.setattr(get_settings(), "uploads_dir", str(tmp_path / "uploads"))
    u = User(email="c@x.com"); db.add(u); db.commit()
    pdf = documents.cover_letter_pdf(text="Experienced with Python, React and FastAPI. " * 5, user_name="C", user_email="c@x.com")
    documents.save_resume(db, u.id, pdf, "Chris_Resume.pdf"); db.commit()
    assert db.get(Resume, u.id).filename == "Chris_Resume.pdf"
    assert documents.load_resume(db, u.id) == pdf

    # A resume left on disk by an older version gets imported once.
    v = User(email="old@x.com"); db.add(v); db.commit()
    legacy = tmp_path / "uploads" / str(v.id) / "resume.pdf"
    legacy.parent.mkdir(parents=True); legacy.write_bytes(pdf)
    assert documents.load_resume(db, v.id) == pdf
    db.commit()
    assert db.get(Resume, v.id) is not None


def test_expired_google_grant_flags_reconnect(db, monkeypatch):
    from google.auth.exceptions import RefreshError

    from app.services import gmail

    monkeypatch.setattr(get_settings(), "token_encryption_key", Fernet.generate_key().decode())
    from app.security import get_cipher

    c = get_cipher()
    u = User(email="c@x.com", encrypted_refresh_token=c.encrypt("r"), encrypted_access_token=c.encrypt("a"),
             token_expiry=datetime(2020, 1, 1, tzinfo=timezone.utc))
    db.add(u); db.commit()

    def boom(self, request):
        raise RefreshError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr(gmail.Credentials, "refresh", boom)
    with pytest.raises(gmail.GmailReconnectRequired):
        gmail.credentials_for(u, db)
    db.refresh(u)
    assert u.gmail_needs_reconnect is True
    with pytest.raises(gmail.GmailReconnectRequired):  # no more calls to Google until they reconnect
        gmail.credentials_for(u, db)


def test_daily_ai_limit(monkeypatch, tmp_path):
    from app.services import llm, usage

    engine = create_engine(f"sqlite:///{tmp_path/'lim.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr("app.db.SessionLocal", sessionmaker(bind=engine))
    monkeypatch.setattr(get_settings(), "ai_daily_call_limit", 2)
    usage._pending.clear()
    with usage.for_user(7):
        usage.check_daily_limit()
        usage.record(purpose="classify", model="m", input_tokens=1, output_tokens=1)
        usage.record(purpose="classify", model="m", input_tokens=1, output_tokens=1)
        with pytest.raises(llm.LLMError, match="Daily AI limit"):
            usage.check_daily_limit()
    usage.check_daily_limit()  # no user context (e.g. tests, admin) -> no limit
    usage._pending.clear()


def test_reconnect_returns_409_and_delete_account_removes_everything(tmp_path, monkeypatch):
    from app.db import get_db
    from app.deps import current_user
    from app.main import app
    from app.services import gmail

    engine = create_engine(f"sqlite:///{tmp_path/'api.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    with Session() as s:
        u = User(email="c@x.com", gmail_needs_reconnect=True)
        s.add(u); s.flush()
        a = Application(user_id=u.id, company="Canva", role="r", status="applied")
        s.add(a); s.flush()
        s.add_all([
            Email(user_id=u.id, application_id=a.id, gmail_id="g", thread_id="t", sender="x@y.z"),
            Event(user_id=u.id, kind="interview", title="i", starts_at=datetime.now(timezone.utc)),
            LLMUsage(user_id=u.id, purpose="classify", model="m"),
            Resume(user_id=u.id, filename="r.pdf", data=b"%PDF"),
            User(email="other@x.com"),
        ])
        s.commit()
        uid = u.id

    def _db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[current_user] = lambda db=Depends(get_db): db.get(User, uid)
    monkeypatch.setattr("httpx.post", lambda *a, **k: None)
    monkeypatch.setattr("app.jobs.SessionLocal", Session)
    try:
        c = TestClient(app)
        assert c.get("/auth/me").json()["gmail_needs_reconnect"] is True
        # Direct Gmail calls get a clear 409...
        assert c.post("/follow-ups/check").status_code == 409
        # ...and background jobs report it as their error.
        assert c.post("/emails/sync").status_code == 202
        job = wait_for(c, "sync")
        assert job["status"] == "error" and job["error"] == "gmail_reconnect"
        assert c.delete("/auth/me").json() == {"ok": True}
    finally:
        app.dependency_overrides.clear()
    with Session() as s:
        assert s.query(User).count() == 1  # only the other user is left
        for model in (Application, Email, Event, LLMUsage, Resume):
            assert s.query(model).count() == 0


def wait_for(client, kind, timeout=5.0):
    import time

    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/jobs/{kind}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_jobs_run_in_background_and_dedupe(tmp_path, monkeypatch):
    import threading

    from app import jobs

    engine = create_engine(f"sqlite:///{tmp_path/'j.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as s:
        s.add(User(id=5, email="j@x.com")); s.commit()
    monkeypatch.setattr("app.jobs.SessionLocal", Session)

    gate = threading.Event()
    calls = []

    def work(db, user):
        calls.append(user.email)
        gate.wait(2)
        return {"ok": user.email}

    first = jobs.start(5, "sync", work)
    second = jobs.start(5, "sync", work)  # already running: same job, no second thread
    assert first is second and first.status == "running"
    assert not jobs.user_lock(5).acquire(blocking=False)  # scheduler would skip this user now
    gate.set()
    for _ in range(100):
        if first.status != "running":
            break
        threading.Event().wait(0.02)
    assert first.status == "done" and first.result == {"ok": "j@x.com"} and calls == ["j@x.com"]
    assert jobs.user_lock(5).acquire(blocking=False)
    jobs.user_lock(5).release()
