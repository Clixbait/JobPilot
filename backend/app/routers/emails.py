from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user
from app.models import Email, User
from app.schemas import DraftRequest, EmailOut, SyncResult
from app.services import gmail
from app.services.classifier import classify_email
from app.services.drafts import generate_reply
from app.services.llm import LLMError
from app.services.tracker import link_email_to_application

router = APIRouter(prefix="/emails", tags=["emails"])

# Bodies are only kept in memory during classification; we store a short snippet.
SNIPPET_CHARS = 500


@router.post("/sync", response_model=SyncResult)
def sync(user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = get_settings()
    creds = gmail.credentials_for(user, db)
    ids = gmail.list_recent_message_ids(creds, settings.sync_window, settings.sync_max_emails)

    known = set(db.scalars(select(Email.gmail_id).where(Email.user_id == user.id)))
    new_ids = [i for i in ids if i not in known]

    job_related, touched = 0, set()
    for gmail_id in new_ids:
        fetched = gmail.fetch_message(creds, gmail_id)
        try:
            result = classify_email(fetched.sender, fetched.subject, fetched.body)
        except LLMError as exc:
            # Stop cleanly; emails classified so far are already saved, the rest
            # get picked up on the next sync.
            raise HTTPException(502, f"AI classification failed: {exc}") from exc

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
            job_related += 1
            app = link_email_to_application(db, email)
            if app:
                touched.add(app.id)
        db.commit()

    return SyncResult(
        fetched=len(ids), new=len(new_ids), job_related=job_related, applications_touched=len(touched)
    )


@router.get("", response_model=list[EmailOut])
def list_emails(
    category: str | None = None,
    include_non_job: bool = False,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q = select(Email).where(Email.user_id == user.id)
    if category:
        q = q.where(Email.category == category)
    elif not include_non_job:
        q = q.where(Email.category != "not_job")
    return db.scalars(q.order_by(Email.received_at.desc()).limit(200)).all()


@router.post("/{email_id}/draft", response_model=EmailOut)
def create_draft(
    email_id: int,
    body: DraftRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    email = db.get(Email, email_id)
    if email is None or email.user_id != user.id:
        raise HTTPException(404, "Email not found")

    creds = gmail.credentials_for(user, db)
    # Re-fetch the full body from Gmail rather than storing it.
    fetched = gmail.fetch_message(creds, email.gmail_id)
    try:
        text = generate_reply(
            category=email.category,
            sender=fetched.sender,
            subject=fetched.subject,
            body=fetched.body,
            user_name=user.name,
            extra_instructions=body.instructions,
        )
    except LLMError as exc:
        raise HTTPException(500, str(exc)) from exc

    draft_id = gmail.create_reply_draft(
        creds,
        to=email.sender,
        subject=email.subject,
        body=text,
        thread_id=email.thread_id,
        in_reply_to=email.message_id_header,
    )
    email.draft_text = text
    email.gmail_draft_id = draft_id
    db.commit()
    return email
