import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.db import Base, engine
from app.routers import applications, auth, emails

settings = get_settings()

# oauthlib refuses plain-http redirects unless told this is local dev.
if settings.backend_url.startswith("http://localhost"):
    os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")
# Google may return scopes in a different order/format; don't treat that as an error.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

# Simple auto-create for the MVP. Swap for Alembic migrations later.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="JobPilot API", version="0.1.0")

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


@app.get("/health")
def health():
    return {"status": "ok"}
