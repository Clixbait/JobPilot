"""API for the "Save to JobPilot" browser extension. Bearer-token auth only."""

from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import token_user
from app.models import Application, User
from app.routers.applications import _out
from app.schemas import ApplicationOut
from app.services.sources import SOURCES

router = APIRouter(prefix="/extension", tags=["extension"])

# Query parameters that identify the job (everything else is tracking noise).
_KEEP_PARAMS = {"jk", "vjk", "jobid", "job_id", "currentjobid", "gh_jid", "id"}


def normalize_url(url: str | None) -> str | None:
    """Same job ad -> same string, whatever tracking parameters are on the link."""
    if not url:
        return None
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.").removeprefix("au.").removeprefix("m.")
    keep = sorted((k.lower(), v) for k, v in parse_qsl(parts.query) if k.lower() in _KEEP_PARAMS)
    path = parts.path.rstrip("/").lower()
    return f"{host}{path}" + (f"?{urlencode(keep)}" if keep else "")


def _clean_url(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip()
    if urlsplit(v).scheme not in ("http", "https"):
        raise ValueError("Job link must be an http(s) URL")
    return v


class Lookup(BaseModel):
    job_url: str | None = Field(default=None, max_length=1000)
    company: str | None = Field(default=None, max_length=200)
    role: str | None = Field(default=None, max_length=200)

    _url = field_validator("job_url")(_clean_url)


class Save(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    status: str = "applied"
    source: str = "other"
    job_url: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=200)
    job_description: str | None = Field(default=None, max_length=50_000)

    _url = field_validator("job_url")(_clean_url)

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in ("lead", "applied"):
            raise ValueError("status must be lead or applied")
        return v

    @field_validator("source")
    @classmethod
    def _source(cls, v: str) -> str:
        return v if v in SOURCES else "other"


class SaveOut(BaseModel):
    created: bool
    application: ApplicationOut


def _find(db: Session, user: User, job_url: str | None, company: str | None, role: str | None) -> Application | None:
    if job_url:
        wanted = normalize_url(job_url)
        for app in db.scalars(select(Application).where(Application.user_id == user.id, Application.job_url.is_not(None))):
            if normalize_url(app.job_url) == wanted:
                return app
    if company and role:
        return db.scalar(select(Application).where(
            Application.user_id == user.id,
            func.lower(Application.company) == company.strip().lower(),
            func.lower(Application.role) == role.strip().lower(),
        ))
    return None


@router.get("/me")
def me(user: User = Depends(token_user)):
    return {"name": user.name, "email": user.email}


@router.post("/lookup")
def lookup(body: Lookup, user: User = Depends(token_user), db: Session = Depends(get_db)):
    app = _find(db, user, body.job_url, body.company, body.role)
    return {"match": _out(app, user) if app else None}


@router.post("/applications", response_model=SaveOut)
def save(body: Save, user: User = Depends(token_user), db: Session = Depends(get_db)):
    description = (body.job_description or "").strip()[:15_000] or None
    existing = _find(db, user, body.job_url, body.company, body.role)
    if existing:
        # Fill in anything we didn't have; never overwrite what's there.
        existing.job_url = existing.job_url or body.job_url
        existing.location = existing.location or body.location
        existing.job_description = existing.job_description or description
        if existing.source in (None, "other"):
            existing.source = body.source
        db.commit()
        return SaveOut(created=False, application=_out(existing, user))

    now = datetime.now(timezone.utc)
    app = Application(
        user_id=user.id, company=body.company.strip(), role=body.role.strip(), status=body.status,
        source=body.source, job_url=body.job_url, location=(body.location or "").strip() or None,
        job_description=description, created_at=now, last_activity=now,
        followup_status="none", followup_count=0,
    )
    db.add(app)
    db.commit()
    db.refresh(app)
    return SaveOut(created=True, application=_out(app, user))

