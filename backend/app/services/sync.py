"""Pull recent emails from Gmail, classify them and update the tracker."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Email, User
from app.services import gmail
from app.services.classifier import classify_email
from app.services.events import save_email_event
from app.services.tracker import link_email_to_application

# Bodies are only kept in memory during classification; we store a short snippet.
SNIPPET_CHARS = 500


@dataclass
class SyncStats:
    fetched: int = 0
    new: int = 0
    job_related: int = 0
    applications_touched: int = 0


def sync_user(db: Session, user: User) -> SyncStats:
    """Raises LLMError if the AI provider fails; everything processed so far is kept."""
    settings = get_settings()
    creds = gmail.credentials_for(user, db)
    ids = gmail.list_recent_message_ids(creds, settings.sync_window, settings.sync_max_emails)

    known = set(db.scalars(select(Email.gmail_id).where(Email.user_id == user.id)))
    new_ids = [i for i in ids if i not in known]
    stats = SyncStats(fetched=len(ids), new=len(new_ids))
    touched: set[int] = set()

    # Oldest first, so the tracker sees events in the order they happened.
    for gmail_id in reversed(new_ids):
        fetched = gmail.fetch_message(creds, gmail_id)
        result = classify_email(fetched.sender, fetched.subject, fetched.body, received_at=fetched.received_at)

        email = Email(
            user_id=user.id,
            gmail_id=fetched.gmail_id,
            thread_id=fetched.thread_id,
            message_id_header=fetched.message_id_header,
            sender=fetched.sender[:500],
            subject=fetched.subject[:1000],
            snippet=fetched.body[:SNIPPET_CHARS],
            received_at=fetched.received_at,
            category=result.category,
            company=result.company,
            role=result.role,
            confidence=result.confidence,
            summary=result.summary,
            suspicious=result.suspicious,
        )
        db.add(email)
        db.flush()

        if result.category != "not_job":
            stats.job_related += 1
            app = link_email_to_application(db, email)
            if app:
                touched.add(app.id)
            save_email_event(db, email, result.event)
        db.commit()

    stats.applications_touched = len(touched)
    return stats
