from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user, real_user
from app.models import ApiToken, Email, User
from app.schemas import SettingsOut, SettingsUpdate
from app.services import tokens
from app.services.documents import MAX_RESUME_BYTES, load_resume, save_resume
from app.services.events import local_tz
from app.services.followups import followup_days, followup_off_sources
from app.services.sources import SOURCES
from app.services.usage import month_summary

router = APIRouter(prefix="/settings", tags=["settings"])


def _usage(db: Session, user: User) -> dict:
    s = get_settings()
    summary = month_summary(db, user.id, local_tz())
    if s.llm_price_input_per_m or s.llm_price_output_per_m:
        summary["estimated_cost_usd"] = round(
            summary["input_tokens"] / 1e6 * s.llm_price_input_per_m
            + summary["output_tokens"] / 1e6 * s.llm_price_output_per_m, 4)
    return summary


def _out(user: User, db: Session) -> SettingsOut:
    s = get_settings()
    return SettingsOut(
        name=user.name,
        email=user.email,
        followup_days=followup_days(user),
        followup_auto_send=bool(user.followup_auto_send),
        about_me=user.about_me,
        has_resume=load_resume(db, user.id) is not None,
        resume_filename=user.resume_filename,
        contact_lookup_enabled=bool(s.hunter_api_key),
        scheduler_enabled=s.scheduler_enabled,
        scheduler_interval_minutes=s.scheduler_interval_minutes,
        followup_off_sources=sorted(followup_off_sources(user)),
        sources=SOURCES,
        prefilter_enabled=user.prefilter_enabled is not False,
        ai_usage=_usage(db, user),
    )


@router.get("", response_model=SettingsOut)
def get_user_settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _out(user, db)


@router.patch("", response_model=SettingsOut)
def update_settings(body: SettingsUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip() or None
    if body.followup_days is not None:
        user.followup_days = body.followup_days
    if body.followup_auto_send is not None:
        user.followup_auto_send = body.followup_auto_send
    if body.about_me is not None:
        user.about_me = body.about_me.strip() or None
    if body.followup_off_sources is not None:
        unknown = set(body.followup_off_sources) - set(SOURCES)
        if unknown:
            raise HTTPException(422, f"Unknown sources: {sorted(unknown)}")
        user.followup_off_sources = ",".join(sorted(set(body.followup_off_sources)))
    if body.prefilter_enabled is not None:
        user.prefilter_enabled = body.prefilter_enabled
    db.commit()
    return _out(user, db)


@router.post("/resume", response_model=SettingsOut)
async def upload_resume(
    file: UploadFile = File(...), user: User = Depends(real_user), db: Session = Depends(get_db)
):
    data = await file.read(MAX_RESUME_BYTES + 1)
    try:
        text = save_resume(db, user.id, data, file.filename or "resume.pdf")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    user.resume_text = text
    user.resume_filename = (file.filename or "resume.pdf")[:300]
    db.commit()
    return _out(user, db)


@router.post("/recheck-skipped")
def recheck_skipped(user: User = Depends(real_user), db: Session = Depends(get_db)):
    """Forget emails the pre-filter skipped, so the next sync looks at them again."""
    removed = db.execute(
        delete(Email).where(Email.user_id == user.id, Email.prefiltered.is_(True))
    ).rowcount
    db.commit()
    return {"removed": removed}


# --- Browser extension tokens ---------------------------------------------------------


class TokenCreate(BaseModel):
    name: str = Field(default="Browser extension", max_length=100)


def _token_out(t: ApiToken) -> dict:
    return {"id": t.id, "name": t.name, "prefix": t.prefix, "created_at": t.created_at, "last_used_at": t.last_used_at}


@router.get("/extension-tokens")
def list_tokens(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.created_at.desc()))
    return [_token_out(t) for t in rows]


@router.post("/extension-tokens", status_code=201)
def create_token(body: TokenCreate, user: User = Depends(real_user), db: Session = Depends(get_db)):
    try:
        row, token = tokens.create(db, user, body.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**_token_out(row), "token": token}  # the only time the token is ever shown


@router.delete("/extension-tokens/{token_id}", status_code=204)
def revoke_token(token_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.get(ApiToken, token_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Token not found")
    db.delete(row)
    db.commit()
