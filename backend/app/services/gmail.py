"""Thin wrapper around the Gmail API.

Only two scopes are requested:
- gmail.readonly: read job-related emails
- gmail.compose:  create drafts (JobPilot never sends on its own)
"""

import base64
import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import User
from app.security import get_cipher

class GmailReconnectRequired(Exception):
    """Google no longer accepts our stored token; the user must sign in again."""


SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]
TOKEN_URI = "https://oauth2.googleapis.com/token"
MAX_BODY_CHARS = 4000


@dataclass
class FetchedEmail:
    gmail_id: str
    thread_id: str
    message_id_header: str | None
    sender: str
    subject: str
    body: str
    received_at: datetime | None


def credentials_for(user: User, db: Session) -> Credentials:
    """Build Google credentials from the user's encrypted tokens, refreshing if needed."""
    if user.gmail_needs_reconnect:
        raise GmailReconnectRequired()
    settings = get_settings()
    cipher = get_cipher()
    creds = Credentials(
        token=cipher.decrypt(user.encrypted_access_token),
        refresh_token=cipher.decrypt(user.encrypted_refresh_token),
        token_uri=TOKEN_URI,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=SCOPES,
    )
    if user.token_expiry:
        # google-auth compares against a naive UTC datetime
        creds.expiry = user.token_expiry.astimezone(timezone.utc).replace(tzinfo=None)
    if not creds.valid and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as exc:
            # invalid_grant: revoked, password changed, or the 7-day limit for
            # apps in Google's testing mode. Only the user can fix it.
            user.gmail_needs_reconnect = True
            db.commit()
            raise GmailReconnectRequired() from exc
        user.encrypted_access_token = cipher.encrypt(creds.token)
        user.token_expiry = creds.expiry.replace(tzinfo=timezone.utc) if creds.expiry else None
        db.commit()
    return creds


def gmail_service(creds: Credentials):
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def get_profile_email(creds: Credentials) -> str:
    return gmail_service(creds).users().getProfile(userId="me").execute()["emailAddress"]


def list_recent_message_ids(creds: Credentials, window: str, max_results: int) -> list[str]:
    query = f"newer_than:{window} -category:promotions -category:social -in:sent"
    resp = (
        gmail_service(creds)
        .users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )
    return [m["id"] for m in resp.get("messages", [])]


def fetch_message(creds: Credentials, gmail_id: str) -> FetchedEmail:
    msg = (
        gmail_service(creds)
        .users()
        .messages()
        .get(userId="me", id=gmail_id, format="full")
        .execute()
    )
    payload = msg.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}

    received_at = None
    if "date" in headers:
        try:
            received_at = parsedate_to_datetime(headers["date"])
        except (TypeError, ValueError):
            received_at = None

    body = _extract_text(payload) or msg.get("snippet", "")
    return FetchedEmail(
        gmail_id=msg["id"],
        thread_id=msg["threadId"],
        message_id_header=headers.get("message-id"),
        sender=headers.get("from", ""),
        subject=headers.get("subject", ""),
        body=body[:MAX_BODY_CHARS],
        received_at=received_at,
    )


def create_reply_draft(
    creds: Credentials,
    *,
    to: str,
    subject: str,
    body: str,
    thread_id: str,
    in_reply_to: str | None,
) -> str:
    """Create a draft reply in the same Gmail thread. Returns the draft id."""
    reply_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    return create_draft(
        creds, to=to, subject=reply_subject, body=body, thread_id=thread_id, in_reply_to=in_reply_to
    )


@dataclass
class Attachment:
    filename: str
    data: bytes
    maintype: str = "application"
    subtype: str = "pdf"


def build_message(
    *,
    to: str,
    subject: str,
    body: str,
    in_reply_to: str | None = None,
    attachments: list[Attachment] | None = None,
) -> EmailMessage:
    message = EmailMessage()
    message["To"] = parseaddr(to)[1] or to
    message["Subject"] = subject
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(body)
    for att in attachments or []:
        message.add_attachment(att.data, maintype=att.maintype, subtype=att.subtype, filename=att.filename)
    return message


def create_draft(
    creds: Credentials,
    *,
    to: str,
    subject: str,
    body: str,
    thread_id: str | None = None,
    in_reply_to: str | None = None,
    attachments: list[Attachment] | None = None,
) -> str:
    """Create a Gmail draft (optionally in an existing thread). Returns the draft id."""
    message = build_message(
        to=to, subject=subject, body=body, in_reply_to=in_reply_to, attachments=attachments
    )
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    payload: dict = {"raw": raw}
    if thread_id:
        payload["threadId"] = thread_id
    draft = gmail_service(creds).users().drafts().create(userId="me", body={"message": payload}).execute()
    return draft["id"]


def send_draft(creds: Credentials, draft_id: str) -> str:
    """Send an existing draft (allowed by the gmail.compose scope). Returns the message id."""
    sent = gmail_service(creds).users().drafts().send(userId="me", body={"id": draft_id}).execute()
    return sent.get("id", "")


# --- helpers -----------------------------------------------------------------


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _strip_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(raw)).strip()


def _extract_text(payload: dict) -> str:
    """Prefer text/plain; fall back to stripped text/html."""
    plain, html_parts = [], []

    def walk(part: dict) -> None:
        mime = part.get("mimeType", "")
        data = part.get("body", {}).get("data")
        if data and mime == "text/plain":
            plain.append(_decode(data))
        elif data and mime == "text/html":
            html_parts.append(_strip_html(_decode(data)))
        for child in part.get("parts", []) or []:
            walk(child)

    walk(payload)
    if plain:
        return "\n".join(plain).strip()
    return "\n".join(html_parts).strip()


def draft_exists(creds: Credentials, draft_id: str) -> bool:
    from googleapiclient.errors import HttpError

    try:
        gmail_service(creds).users().drafts().get(userId="me", id=draft_id, format="minimal").execute()
        return True
    except HttpError as exc:
        if getattr(exc, "status_code", None) == 404 or (exc.resp is not None and exc.resp.status == 404):
            return False
        raise


@dataclass
class SentMessage:
    gmail_id: str
    thread_id: str
    recipients: set[str]
    sent_at: datetime


def list_sent_since(creds: Credentials, since: datetime, max_results: int = 100) -> list[SentMessage]:
    """The user's sent emails since `since` (recipients + thread), newest first."""
    from email.utils import getaddresses

    svc = gmail_service(creds).users().messages()
    query = f"in:sent after:{int(since.timestamp())}"
    ids = [m["id"] for m in svc.list(userId="me", q=query, maxResults=max_results).execute().get("messages", [])]
    out: list[SentMessage] = []
    for mid in ids:
        msg = svc.get(userId="me", id=mid, format="metadata", metadataHeaders=["To", "Cc"]).execute()
        headers = [h["value"] for h in msg.get("payload", {}).get("headers", [])]
        recipients = {addr.lower() for _, addr in getaddresses(headers) if addr}
        sent_at = datetime.fromtimestamp(int(msg.get("internalDate", "0")) / 1000, tz=timezone.utc)
        out.append(SentMessage(msg["id"], msg["threadId"], recipients, sent_at))
    return out
