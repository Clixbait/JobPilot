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
from app.routers import applications, auth, emails, insights, jobs as jobs_router, upcoming, settings as settings_router
from app.migrate import run_migrations
from app.scheduler import start_scheduler
from app.services import usage  # noqa: F401  (saves AI token usage on commit)
from app.services.gmail import GmailReconnectRequired
from app.services.sources import backfill_sources

settings = get_settings()
logging.basicConfig(level=logging.INFO)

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


app = FastAPI(title="JobPilot API", version="0.2.0", lifespan=lifespan)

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
    https_only=settings.backend_url.startswith("https://"),
    max_age=60 * 60 * 24 * 7,
)

app.include_router(auth.router)
app.include_router(emails.router)
app.include_router(applications.router)
app.include_router(settings_router.router)
app.include_router(upcoming.router)
app.include_router(insights.router)
app.include_router(jobs_router.router)


@app.exception_handler(GmailReconnectRequired)
async def _gmail_reconnect(_: Request, __: GmailReconnectRequired):
    return JSONResponse({"detail": "gmail_reconnect"}, status_code=409)


@app.get("/health")
def health():
    """Used by Railway's health check: the app is up and the database answers."""
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
