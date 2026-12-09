from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import jobs
from app.db import get_db
from app.deps import current_user, real_user
from app.models import Email, User
from app.schemas import DraftRequest, EmailOut, SyncResult
from app.services import gmail, usage
from app.services.drafts import generate_reply
from app.services.llm import LLMError
from app.services.followups import reconcile_drafts
from app.services.sync import sync_user

router = APIRouter(prefix="/emails", tags=["emails"])


def _sync_job(db: Session, user: User) -> dict:
    stats = sync_user(db, user)  # emails processed before an AI error are kept
    # Also notice follow-up drafts the user has sent from Gmail since last time.
    reconcile_drafts(db, user, gmail.credentials_for(user, db))
    return SyncResult(**stats.__dict__).model_dump()


@router.post("/sync", status_code=202)
def sync(user: User = Depends(real_user)):
    """Start a sync in the background; poll GET /jobs/sync for the result."""
    job = jobs.start(user.id, "sync", _sync_job)
    return {"job": "sync", "status": job.status}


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
    user: User = Depends(real_user),
    db: Session = Depends(get_db),
):
    email = db.get(Email, email_id)
    if email is None or email.user_id != user.id:
        raise HTTPException(404, "Email not found")

    creds = gmail.credentials_for(user, db)
    # Re-fetch the full body from Gmail rather than storing it.
    fetched = gmail.fetch_message(creds, email.gmail_id)
    try:
        with usage.for_user(user.id):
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
