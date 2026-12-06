"""Turn classified emails into job applications with a status pipeline."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Application, Email
from app.services.contacts import address_of, is_usable_reply_address
from app.services.sources import detect_source, merge_source

CATEGORY_TO_STATUS = {
    "recruiter_outreach": "lead",
    "application_confirmation": "applied",
    "assessment": "assessment",
    "interview": "interview",
    "offer": "offer",
    "rejection": "rejected",
}

STATUS_RANK = {
    "lead": 0, "applied": 1, "followed_up": 2, "assessment": 3, "interview": 4, "offer": 5, "rejected": 5,
}
STATUSES = list(STATUS_RANK)
UNKNOWN_ROLE = "Unknown role"


def _clean(value: str | None) -> str | None:
    if not value:
        return None
    value = " ".join(value.split()).strip()
    return value[:200] or None


def should_update(current: str, new: str) -> bool:
    """Statuses only move forward, except a rejection which always applies."""
    if new == "rejected":
        return True
    if current in ("offer", "rejected"):
        return False
    return STATUS_RANK[new] >= STATUS_RANK[current]


def link_email_to_application(db: Session, email: Email) -> Application | None:
    status = CATEGORY_TO_STATUS.get(email.category)
    company = _clean(email.company)
    if status is None or company is None:
        return None

    role = _clean(email.role) or UNKNOWN_ROLE
    app = db.scalar(
        select(Application).where(
            Application.user_id == email.user_id,
            func.lower(Application.company) == company.lower(),
            func.lower(Application.role) == role.lower(),
        )
    )
    # If the role is unknown, attach to the most recent application at that company.
    if app is None and role == UNKNOWN_ROLE:
        app = db.scalar(
            select(Application)
            .where(
                Application.user_id == email.user_id,
                func.lower(Application.company) == company.lower(),
            )
            .order_by(Application.last_activity.desc())
        )

    when = email.received_at or datetime.now(timezone.utc)
    if app is None:
        app = Application(
            user_id=email.user_id, company=company, role=role, status=status, last_activity=when
        )
        db.add(app)
        db.flush()
    else:
        if should_update(app.status, status):
            app.status = status
        if app.role == UNKNOWN_ROLE and role != UNKNOWN_ROLE:
            app.role = role
        app.last_activity = max(_aware(app.last_activity), _aware(when))

    email.application_id = app.id
    app.source = merge_source(app.source, detect_source(email.sender, f"{email.subject}\n{email.snippet}"))
    _update_contact(app, email, when)
    return app


def _update_contact(app: Application, email: Email, when: datetime) -> None:
    """Remember the latest company message so follow-ups reply in that thread."""
    latest = app.last_activity is None or _aware(when) >= _aware(app.last_activity)
    if latest or not app.thread_id:
        app.thread_id = email.thread_id
        app.last_message_id = email.message_id_header
        app.last_subject = email.subject
    # Never overwrite an address the user typed in themselves.
    if app.contact_source != "manual" and is_usable_reply_address(email.sender):
        app.contact_email = address_of(email.sender)
        app.contact_source = "thread"


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
