import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import ApiToken, Application, User
from app.routers.extension import normalize_url


@pytest.fixture
def env(tmp_path, monkeypatch):
    from app.db import get_db
    from app.main import app

    engine = create_engine(f"sqlite:///{tmp_path/'ext.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = _db
    with Session() as db:
        db.add_all([User(id=1, email="chris@example.com", name="Chris"), User(id=2, email="other@example.com")])
        db.commit()
    yield app, Session
    app.dependency_overrides.clear()


@pytest.fixture
def web(env):
    """Website client signed in as user 1."""
    from app.deps import current_user

    app, Session = env
    with Session() as db:
        user = db.get(User, 1)
    app.dependency_overrides[current_user] = lambda: user
    yield TestClient(app)
    app.dependency_overrides.pop(current_user, None)


def make_token(web) -> str:
    r = web.post("/settings/extension-tokens", json={"name": "Laptop Chrome"})
    assert r.status_code == 201
    token = r.json()["token"]
    assert token.startswith("jp_") and len(token) > 40
    return token


def test_tokens_are_hashed_listed_and_revocable(env, web):
    app, Session = env
    token = make_token(web)
    with Session() as db:
        row = db.query(ApiToken).one()
        assert token not in (row.token_hash, row.prefix) and row.prefix == token[:10]

    listed = web.get("/settings/extension-tokens").json()
    assert len(listed) == 1 and "token" not in listed[0] and listed[0]["name"] == "Laptop Chrome"

    ext = TestClient(app, headers={"Authorization": f"Bearer {token}"})
    assert ext.get("/extension/me").json() == {"name": "Chris", "email": "chris@example.com"}

    assert web.delete(f"/settings/extension-tokens/{listed[0]['id']}").status_code == 204
    assert ext.get("/extension/me").status_code == 401  # revoked = dead immediately


def test_extension_routes_need_a_valid_token(env, web):
    app, _ = env
    plain = TestClient(app)
    assert plain.get("/extension/me").status_code == 401
    assert TestClient(app, headers={"Authorization": "Bearer jp_nope"}).get("/extension/me").status_code == 401
    assert TestClient(app, headers={"Authorization": "Basic abc"}).get("/extension/me").status_code == 401
    # A signed-in website session is NOT enough: the cookie is ignored here.
    assert web.get("/extension/me").status_code == 401


def test_save_and_dedupe(env, web):
    app, Session = env
    ext = TestClient(app, headers={"Authorization": f"Bearer {make_token(web)}", "Origin": "chrome-extension://abc"})
    job = {
        "company": "Bluegum Software", "role": "Graduate Software Engineer", "source": "seek",
        "job_url": "https://www.seek.com.au/job/81234567?type=standard&ref=search-standalone#sol=abc",
        "location": "Sydney NSW", "job_description": "Build things. " * 2000,
    }
    r = ext.post("/extension/applications", json=job)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    app_out = body["application"]
    assert app_out["status"] == "applied" and app_out["source"] == "seek" and app_out["location"] == "Sydney NSW"
    assert len(app_out["job_description"]) == 15_000  # trimmed

    # Same ad with different tracking junk -> found, not duplicated.
    same = "https://seek.com.au/job/81234567/?ref=recom"
    assert ext.post("/extension/lookup", json={"job_url": same}).json()["match"]["id"] == app_out["id"]
    r = ext.post("/extension/applications", json={**job, "job_url": same, "role": "graduate software engineer"})
    assert r.json()["created"] is False
    # Matching by company + role (any case) works too.
    m = ext.post("/extension/lookup", json={"company": "BLUEGUM software", "role": "Graduate Software Engineer"})
    assert m.json()["match"]["id"] == app_out["id"]
    assert ext.post("/extension/lookup", json={"company": "Nope", "role": "x"}).json() == {"match": None}

    with Session() as db:
        assert db.query(Application).count() == 1

    # Another user's token can't see it.
    with Session() as db:
        other = db.get(User, 2)
    from app.deps import current_user

    app.dependency_overrides[current_user] = lambda: other
    other_token = TestClient(app).post("/settings/extension-tokens", json={}).json()["token"]
    other_ext = TestClient(app, headers={"Authorization": f"Bearer {other_token}"})
    assert other_ext.post("/extension/lookup", json={"job_url": same}).json() == {"match": None}


def test_save_validation(env, web):
    app, _ = env
    ext = TestClient(app, headers={"Authorization": f"Bearer {make_token(web)}"})
    base = {"company": "A", "role": "B"}
    assert ext.post("/extension/applications", json={**base, "job_url": "javascript:alert(1)"}).status_code == 422
    assert ext.post("/extension/applications", json={**base, "status": "offer"}).status_code == 422
    r = ext.post("/extension/applications", json={**base, "status": "lead", "source": "made-up"})
    assert r.json()["application"]["status"] == "lead" and r.json()["application"]["source"] == "other"


def test_token_limits_and_demo(env, web):
    app, Session = env
    for _ in range(5):
        make_token(web)
    assert web.post("/settings/extension-tokens", json={}).status_code == 400

    from app.deps import current_user

    with Session() as db:
        demo = User(email="d@demo.example", is_demo=True)
        db.add(demo)
        db.commit()
    app.dependency_overrides[current_user] = lambda: demo
    assert TestClient(app).post("/settings/extension-tokens", json={}).status_code == 403


@pytest.mark.parametrize("a,b", [
    ("https://www.seek.com.au/job/123?ref=x#y", "https://seek.com.au/job/123/"),
    ("https://www.linkedin.com/jobs/view/987/?trk=abc&refId=1", "https://linkedin.com/jobs/view/987"),
    ("https://au.indeed.com/viewjob?jk=abc123&from=serp", "https://indeed.com/viewjob?jk=abc123"),
])
def test_normalize_url_matches(a, b):
    assert normalize_url(a) == normalize_url(b)


def test_normalize_url_keeps_job_ids_apart():
    assert normalize_url("https://au.indeed.com/viewjob?jk=1") != normalize_url("https://au.indeed.com/viewjob?jk=2")
