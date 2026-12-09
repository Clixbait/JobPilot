from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import jobs
from app.db import get_db
from app.deps import current_user, real_user
from app.models import Application, Email, Event, User
from app.services import gmail, usage
from app.services.prefilter import trim_body
from app.services.classifier import classify_email
from app.services.events import agenda, parse_local, save_email_event
from app.services.llm import LLMError

router = APIRouter(prefix="/upcoming", tags=["upcoming"])

RESCAN_CATEGORIES = ("interview", "assessment", "offer")
RESCAN_LIMIT = 20


class AgendaItemOut(BaseModel):
    key: str
    kind: str
    title: str
    company: str | None
    application_id: int | None
    event_id: int | None
    starts_at: datetime
    all_day: bool
    overdue: bool
    calendar_url: str | None


class EventCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    kind: str = Field(default="other", pattern="^(interview|assessment|deadline|other)$")
    start: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2})?$")  # local time
    application_id: int | None = None


class EventUpdate(BaseModel):
    done: bool


@router.get("", response_model=list[AgendaItemOut])
def get_upcoming(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [AgendaItemOut(**item.__dict__) for item in agenda(db, user)]


@router.post("/events", status_code=201)
def add_event(body: EventCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.application_id is not None:
        app = db.get(Application, body.application_id)
        if app is None or app.user_id != user.id:
            raise HTTPException(404, "Application not found")
    try:
        starts_at, all_day = parse_local(body.start)
    except ValueError as exc:
        raise HTTPException(422, "Invalid date") from exc
    event = Event(
        user_id=user.id, application_id=body.application_id, kind=body.kind, title=body.title.strip(),
        starts_at=starts_at, all_day=all_day, source="manual",
    )
    db.add(event)
    db.commit()
    return {"id": event.id}


@router.patch("/events/{event_id}")
def update_event(event_id: int, body: EventUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    event = db.get(Event, event_id)
    if event is None or event.user_id != user.id:
        raise HTTPException(404, "Event not found")
    event.done = body.done
    db.commit()
    return {"ok": True}


@router.post("/rescan", status_code=202)
def rescan(user: User = Depends(real_user)):
    """Look for dates in older interview/assessment/offer emails (background job)."""
    job = jobs.start(user.id, "rescan", _rescan_job)
    return {"job": "rescan", "status": job.status}


def _rescan_job(db: Session, user: User) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=45)
    done_ids = select(Event.email_id).where(Event.user_id == user.id, Event.email_id.is_not(None))
    emails = db.scalars(
        select(Email)
        .where(
            Email.user_id == user.id,
            Email.category.in_(RESCAN_CATEGORIES),
            Email.received_at >= since,
            Email.id.not_in(done_ids),
        )
        .order_by(Email.received_at.desc())
        .limit(RESCAN_LIMIT)
    ).all()
    if not emails:
        return {"checked": 0, "found": 0}

    creds = gmail.credentials_for(user, db)
    found = 0
    for email in emails:
        fetched = gmail.fetch_message(creds, email.gmail_id)
        try:
            with usage.for_user(user.id):
                result = classify_email(
                    fetched.sender, fetched.subject, trim_body(fetched.body), received_at=fetched.received_at
                )
        except LLMError:
            db.commit()  # keep the dates found so far
            raise
        if save_email_event(db, email, result.event):
            found += 1
    db.commit()
    return {"checked": len(emails), "found": found}
