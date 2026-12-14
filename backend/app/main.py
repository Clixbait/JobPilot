import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.db import SessionLocal, engine
from app.routers import applications, auth, emails, insights, jobs as jobs_router, upcoming, settings as settings_router, extension
from app.hardening import BodyLimit, OriginCheck, RateLimit, SecurityHeaders
from app.migrate import run_migrations
from app.scheduler import start_scheduler
from app.services import usage  # noqa: F401  (saves AI token usage on commit)
from app.services.gmail import GmailReconnectRequired
from app.services.sources import backfill_sources

settings = get_settings()
logging.basicConfig(level=logging.INFO)
settings.check_production_secrets()  # fail fast on weak/missing secrets

# oauthlib refuses plain-http redirects unless told this is local dev.
if settings.backend_url.startswith("http://localhost"):
    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
# Google may return scopes in a different order/format; don't treat that as an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

# Bring the database schema up to date (Alembic migrations).
logging.getLogger("jobpilot").info("Database: %s", run_migrations(engine))
with SessionLocal() as _db:
    backfill_sources(_db)


@asynccontextmanager
async def lifespan(_: FastAPI):
    scheduler = start_scheduler()
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


# No public API docs in production: they'd map every endpoint for an attacker.
_docs = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="JobPilot API", version="0.2.0", lifespan=lifespan, **_docs)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    same_site="lax",
    https_only=settings.is_production,
    max_age=60 * 60 * 24 * 7,
    # __Host- cookies must be Secure, host-only and Path=/, so no other
    # subdomain can set or overwrite them.
    session_cookie="__Host-jp_session" if settings.is_production else "jp_session",
)
# Added last = runs first. Order (outer -> inner): headers, rate limit, size limit, origin check.
# /extension/* uses bearer tokens only (never the cookie), so it can't be forged cross-site.
app.add_middleware(OriginCheck, allowed=[settings.frontend_url, settings.backend_url], exempt_prefixes=("/extension/",))
app.add_middleware(BodyLimit, default=1_000_000, overrides={"/settings/resume": 6_000_000})
app.add_middleware(
    RateLimit,
    enabled=settings.rate_limit_enabled,
    exempt={"/health"},
    default=(300, 60),  # 300 requests a minute per IP
    rules=[
        ("POST", "/auth/demo", 5, 3600),  # each one creates an account
        ("GET", "/auth/google/", 20, 600),
        ("POST", "/emails/", 30, 600),  # sync + AI reply drafts
        ("POST", "/follow-ups/run", 20, 600),
        ("POST", "/applications/", 60, 600),
        ("POST", "/extension/", 120, 600),
    ],
)
app.add_middleware(SecurityHeaders, hsts=settings.is_production)

app.include_router(auth.router)
app.include_router(emails.router)
app.include_router(applications.router)
app.include_router(settings_router.router)
app.include_router(upcoming.router)
app.include_router(insights.router)
app.include_router(jobs_router.router)
app.include_router(extension.router)


@app.exception_handler(GmailReconnectRequired)
async def _gmail_reconnect(_: Request, __: GmailReconnectRequired):
    return JSONResponse({"detail": "gmail_reconnect"}, status_code=409)


@app.get("/health")
def health():
    """Used by Railway's health check: the app is up and the database answers."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
