from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import jobs
from app.db import get_db
from app.deps import current_user, real_user
from app.models import Application, User
from app.schemas import (
    ApplicationCreate,
    ApplicationOut,
    ApplicationUpdate,
    FollowupRunOut,
    Stats,
)
from app.services import gmail
from app.services.contacts import is_valid_email
from app.services.followups import (
    ELIGIBLE_STATUSES,
    due_date,
    follow_up,
    followups_enabled_for,
    mark_followed_up,
    reconcile_drafts,
    run_followups,
)
from app.services.sources import SOURCES
from app.services.tracker import STATUSES

router = APIRouter(tags=["applications"])


def _out(app: Application, user: User) -> ApplicationOut:
    out = ApplicationOut.model_validate(app)
    out.followups_enabled = followups_enabled_for(app, user)
    if out.followups_enabled and app.status in ELIGIBLE_STATUSES and not app.followup_count:
        out.followup_due_at = due_date(app, user)
    return out


def _get_app(db: Session, user: User, app_id: int) -> Application:
    app = db.get(Application, app_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    return app


@router.get("/applications", response_model=list[ApplicationOut])
def list_applications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = (
        select(Application)
        .where(Application.user_id == user.id)
        .order_by(Application.last_activity.desc())
    )
    return [_out(a, user) for a in db.scalars(q).all()]


@router.post("/applications", response_model=ApplicationOut, status_code=201)
def create_application(
    body: ApplicationCreate, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    """Add an application you made on a website (no confirmation email)."""
    company, role = body.company.strip(), body.role.strip()
    exists = db.scalar(
        select(Application).where(
            Application.user_id == user.id,
            func.lower(Application.company) == company.lower(),
            func.lower(Application.role) == role.lower(),
        )
    )
    if exists:
        raise HTTPException(409, "You already have this application in the tracker")

    contact = (body.contact_email or "").strip().lower() or None
    if contact and not is_valid_email(contact):
        raise HTTPException(422, "Contact email doesn't look valid")
    if body.source not in SOURCES:
        raise HTTPException(422, f"source must be one of {list(SOURCES)}")

    when = body.applied_on or datetime.now(timezone.utc)
    app = Application(
        user_id=user.id,
        company=company,
        role=role,
        status="applied",
        source=body.source,
        last_activity=when,
        created_at=when,
        contact_email=contact,
        contact_source="manual" if contact else None,
        job_description=(body.job_description or "").strip() or None,
        followup_status="none",
        followup_count=0,
    )
    db.add(app)
    db.commit()
    return _out(app, user)


@router.patch("/applications/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int,
    body: ApplicationUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    app = _get_app(db, user, app_id)
    if body.status is not None:
        if body.status not in STATUSES:
            raise HTTPException(422, f"status must be one of {STATUSES}")
        if body.status == "followed_up":
            # Followed up yourself (phone, LinkedIn message...) or sent the draft.
            mark_followed_up(app, datetime.now(timezone.utc))
        app.status = body.status
    if body.source is not None:
        if body.source not in SOURCES:
            raise HTTPException(422, f"source must be one of {list(SOURCES)}")
        app.source = body.source
    if body.contact_email is not None:
        contact = body.contact_email.strip().lower()
        if contact and not is_valid_email(contact):
            raise HTTPException(422, "Contact email doesn't look valid")
        app.contact_email = contact or None
        app.contact_source = "manual" if contact else None
        if app.followup_status == "needs_contact":
            app.followup_status, app.followup_note = "none", None
    if body.job_description is not None:
        app.job_description = body.job_description.strip() or None
    db.commit()
    return _out(app, user)


@router.delete("/applications/{app_id}", status_code=204)
def delete_application(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = _get_app(db, user, app_id)
    for email in app.emails:
        email.application_id = None
    db.delete(app)
    db.commit()


@router.post("/applications/{app_id}/follow-up", response_model=ApplicationOut)
def follow_up_now(app_id: int, user: User = Depends(real_user), db: Session = Depends(get_db)):
    """Follow up on one application right now, even if it isn't due yet."""
    app = _get_app(db, user, app_id)
    if app.status in ("offer", "rejected"):
        raise HTTPException(409, f"This application is already '{app.status}'")
    creds = gmail.credentials_for(user, db)
    follow_up(db, user, app, creds)
    return _out(app, user)


def _followups_job(db: Session, user: User) -> dict:
    creds = gmail.credentials_for(user, db)
    reconcile_drafts(db, user, creds)
    r = run_followups(db, user, creds)
    return FollowupRunOut(
        due=r.due, drafted=r.drafted, sent=r.sent, needs_contact=r.needs_contact, failed=r.failed,
        details=r.details,
    ).model_dump()


@router.post("/follow-ups/run", status_code=202)
def run_due_followups(user: User = Depends(real_user)):
    """Process every due application in the background; poll GET /jobs/followups."""
    job = jobs.start(user.id, "followups", _followups_job)
    return {"job": "followups", "status": job.status}


@router.post("/follow-ups/check")
def check_sent_followups(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Cheap check the dashboard calls when you come back to the tab (e.g. after
    hitting Send in Gmail): moves any followed-up applications along."""
    if user.is_demo:
        return {"moved": 0}
    moved = reconcile_drafts(db, user, gmail.credentials_for(user, db))
    return {"moved": moved}


@router.get("/stats", response_model=Stats)
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    by_status = {s: 0 for s in STATUSES}
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1

    # Leads (recruiter outreach) aren't applications the user sent.
    sent = len(apps) - by_status["lead"]
    responded = sum(by_status[s] for s in ("assessment", "interview", "offer", "rejected"))
    interviewed = by_status["interview"] + by_status["offer"]
    return Stats(
        total_applications=len(apps),
        by_status=by_status,
        response_rate=round(responded / sent, 3) if sent else 0.0,
        interview_rate=round(interviewed / sent, 3) if sent else 0.0,
    )
