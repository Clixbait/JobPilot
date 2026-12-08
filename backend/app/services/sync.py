"""Pull recent emails from Gmail, classify them and update the tracker."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Application, Email, User
from app.services import gmail, usage
from app.services.contacts import ATS_DOMAINS, address_of
from app.services.prefilter import decide, trim_body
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
    skipped: int = 0  # skipped by the free pre-filter, never sent to the AI
    ai_checked: int = 0


_FREEMAIL = ("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "live.com")


def _known_context(db: Session, user_id: int) -> tuple[set[str], set[str]]:
    """Threads and company email domains already linked to applications."""
    threads = set(db.scalars(select(Email.thread_id).where(Email.user_id == user_id, Email.application_id.is_not(None))))
    threads |= {t for t in db.scalars(select(Application.thread_id).where(Application.user_id == user_id)) if t}
    addresses = list(db.scalars(select(Email.sender).where(Email.user_id == user_id, Email.application_id.is_not(None))))
    addresses += [a for a in db.scalars(select(Application.contact_email).where(Application.user_id == user_id)) if a]
    domains = set()
    for a in addresses:
        d = address_of(a).partition("@")[2]
        if d and d not in _FREEMAIL and not any(d == x or d.endswith("." + x) for x in ATS_DOMAINS):
            domains.add(d)
    return threads, domains


def sync_user(db: Session, user: User) -> SyncStats:
    """Raises LLMError if the AI provider fails; everything processed so far is kept."""
    with usage.for_user(user.id):
        return _sync(db, user)


def _sync(db: Session, user: User) -> SyncStats:
    settings = get_settings()
    creds = gmail.credentials_for(user, db)
    ids = gmail.list_recent_message_ids(creds, settings.sync_window, settings.sync_max_emails)

    known = set(db.scalars(select(Email.gmail_id).where(Email.user_id == user.id)))
    new_ids = [i for i in ids if i not in known]
    stats = SyncStats(fetched=len(ids), new=len(new_ids))
    touched: set[int] = set()
    threads, domains = _known_context(db, user.id) if user.prefilter_enabled is not False else (set(), set())

    # Oldest first, so the tracker sees events in the order they happened.
    for gmail_id in reversed(new_ids):
        fetched = gmail.fetch_message(creds, gmail_id)
        body = trim_body(fetched.body)

        if user.prefilter_enabled is not False:
            verdict = decide(fetched.sender, fetched.subject, body, thread_id=fetched.thread_id,
                             known_threads=threads, known_domains=domains)
            if not verdict.send_to_ai:
                db.add(Email(
                    user_id=user.id, gmail_id=fetched.gmail_id, thread_id=fetched.thread_id,
                    message_id_header=fetched.message_id_header, sender=fetched.sender[:500],
                    subject=fetched.subject[:1000], snippet=body[:SNIPPET_CHARS], received_at=fetched.received_at,
                    category="not_job", summary=f"Skipped by pre-filter: {verdict.reason}", prefiltered=True,
                ))
                db.commit()
                stats.skipped += 1
                continue

        stats.ai_checked += 1
        result = classify_email(fetched.sender, fetched.subject, body, received_at=fetched.received_at)

        email = Email(
            user_id=user.id,
            gmail_id=fetched.gmail_id,
            thread_id=fetched.thread_id,
            message_id_header=fetched.message_id_header,
            sender=fetched.sender[:500],
            subject=fetched.subject[:1000],
            snippet=body[:SNIPPET_CHARS],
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
                threads.add(email.thread_id)  # later emails in this thread skip the filter
            save_email_event(db, email, result.event)
        db.commit()

    stats.applications_touched = len(touched)
    return stats
