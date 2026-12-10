import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.config import Settings, get_settings
from app.hardening import BodyLimit, OriginCheck, RateLimit, SecurityHeaders


def _app(*middleware):
    async def ok(request):
        body = await request.body()
        return JSONResponse({"ok": True, "bytes": len(body)})

    app = Starlette(routes=[Route("/{path:path}", ok, methods=["GET", "POST", "PATCH", "DELETE"])])
    for cls, kwargs in middleware:
        app.add_middleware(cls, **kwargs)
    return app


def test_security_headers_on_real_app():
    from app.main import app

    r = TestClient(app).get("/health")
    for header in ("x-content-type-options", "x-frame-options", "content-security-policy", "referrer-policy"):
        assert header in r.headers
    assert r.headers["cache-control"] == "no-store"
    assert "server" not in r.headers
    assert "strict-transport-security" not in r.headers  # only in production (https)

    prod = TestClient(_app((SecurityHeaders, {"hsts": True})))
    assert prod.get("/x").headers["strict-transport-security"].startswith("max-age=")


def test_cross_site_writes_blocked():
    c = TestClient(_app((OriginCheck, {"allowed": ["https://jobpilot.example"]})))
    assert c.post("/a", headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/a", headers={"Referer": "https://evil.example/page"}).status_code == 403
    assert c.post("/a", headers={"Origin": "https://jobpilot.example"}).status_code == 200
    assert c.post("/a").status_code == 200  # no browser context, so no victim cookie
    assert c.get("/a", headers={"Origin": "https://evil.example"}).status_code == 200  # reads are harmless

    # And on the real app: a forged demo sign-in from another site is refused.
    from app.main import app

    assert TestClient(app).post("/auth/demo", headers={"Origin": "https://evil.example"}).status_code == 403


def test_oversized_bodies_rejected():
    c = TestClient(_app((BodyLimit, {"default": 1000, "overrides": {"/upload": 5000}})))
    assert c.post("/a", content=b"x" * 999).status_code == 200
    assert c.post("/a", content=b"x" * 1001).status_code == 413
    assert c.post("/upload", content=b"x" * 4000).status_code == 200

    def chunks():  # no Content-Length: counted as it streams in
        for _ in range(5):
            yield b"x" * 400

    assert c.post("/a", content=chunks()).status_code == 413


def test_rate_limits():
    rl = RateLimit(None, rules=[("POST", "/auth/demo", 2, 60)], default=(3, 10))
    assert rl.check("1.1.1.1", "POST", "/auth/demo", now=0) == 0
    assert rl.check("1.1.1.1", "POST", "/auth/demo", now=1) == 0
    assert rl.check("1.1.1.1", "POST", "/auth/demo", now=2) == pytest.approx(58)
    assert rl.check("2.2.2.2", "POST", "/auth/demo", now=2) == 0  # per IP
    assert rl.check("1.1.1.1", "POST", "/auth/demo", now=61) == 0  # window slid
    for t in range(3):
        assert rl.check("1.1.1.1", "GET", "/applications", now=t) == 0
    assert rl.check("1.1.1.1", "GET", "/applications", now=3) > 0

    c = TestClient(_app((RateLimit, {"rules": [], "default": (2, 60), "exempt": {"/health"}})))
    assert [c.get("/a").status_code for _ in range(3)] == [200, 200, 429]
    r = c.get("/a")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert c.get("/health").status_code == 200  # health checks never limited


def test_production_refuses_weak_secrets():
    base = dict(backend_url="https://api.example", frontend_url="https://app.example")
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        Settings(**base, session_secret="short", token_encryption_key=Fernet.generate_key().decode()).check_production_secrets()
    with pytest.raises(RuntimeError, match="TOKEN_ENCRYPTION_KEY"):
        Settings(**base, session_secret="s" * 48, token_encryption_key="nope").check_production_secrets()
    Settings(**base, session_secret="s" * 48, token_encryption_key=Fernet.generate_key().decode()).check_production_secrets()
    Settings().check_production_secrets()  # local dev: anything goes


def test_bad_pdfs_rejected_cleanly():
    from app.services.documents import extract_pdf_text

    with pytest.raises(ValueError, match="Couldn't read"):
        extract_pdf_text(b"%PDF-1.7 this is not really a pdf")

    from fpdf import FPDF

    pdf = FPDF()
    for _ in range(12):
        pdf.add_page()
    with pytest.raises(ValueError, match="pages or fewer"):
        extract_pdf_text(bytes(pdf.output()))
