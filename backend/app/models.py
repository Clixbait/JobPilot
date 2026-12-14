from datetime import datetime, timezone

from sqlalchemy import Float, LargeBinary, false as sa_false, true as sa_true, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    # OAuth tokens are stored encrypted (see app/security.py), never in plain text.
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text)
    encrypted_access_token: Mapped[str | None] = mapped_column(Text)
    token_expiry: Mapped[datetime | None] = mapped_column(UTCDateTime())

    # Follow-up settings
    followup_days: Mapped[int | None] = mapped_column(Integer)
    followup_auto_send: Mapped[bool | None] = mapped_column(default=False)
    about_me: Mapped[str | None] = mapped_column(Text)  # short blurb used in cover letters
    resume_filename: Mapped[str | None] = mapped_column(String(300))
    resume_text: Mapped[str | None] = mapped_column(Text)
    # Comma-separated job sources with follow-ups switched off (None = default: seek)
    followup_off_sources: Mapped[str | None] = mapped_column(String(200))
    # Skip obviously non-job emails without asking the AI (saves tokens).
    prefilter_enabled: Mapped[bool] = mapped_column(default=True, server_default=sa_true())
    # Set when Google rejects our refresh token (e.g. the 7-day limit for apps in
    # testing mode); the dashboard asks the user to reconnect.
    gmail_needs_reconnect: Mapped[bool] = mapped_column(default=False, server_default=sa_false())
    # Throwaway "Try the demo" account: sample data, no Gmail, deleted after a day.
    is_demo: Mapped[bool] = mapped_column(default=False, server_default=sa_false(), index=True)

    emails: Mapped[list["Email"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    applications: Mapped[list["Application"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Application(Base):
    """One job application, built up automatically from related emails (or added manually)."""

    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "company", "role", name="uq_app_company_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    company: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(200), default="Unknown role")
    # lead | applied | followed_up | assessment | interview | offer | rejected
    status: Mapped[str] = mapped_column(String(30), default="applied")
    # Where the application was made: seek | linkedin | indeed | gradconnection | prosple | company | other
    source: Mapped[str | None] = mapped_column(String(30))
    last_activity: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    # Who to contact. source: thread (a real reply address from their email),
    # manual (entered by the user), lookup (company's public role-based address via Hunter.io)
    contact_email: Mapped[str | None] = mapped_column(String(320))
    contact_source: Mapped[str | None] = mapped_column(String(20))
    # Last message from the company, so a follow-up lands in the same Gmail thread.
    thread_id: Mapped[str | None] = mapped_column(String(100))
    last_message_id: Mapped[str | None] = mapped_column(String(500))
    last_subject: Mapped[str | None] = mapped_column(String(1000))
    job_description: Mapped[str | None] = mapped_column(Text)  # optional, improves cover letters
    job_url: Mapped[str | None] = mapped_column(String(1000))  # the job ad (saved by the extension)
    location: Mapped[str | None] = mapped_column(String(200))

    # Follow-up state: none | drafted | sent | needs_contact | failed
    followup_status: Mapped[str | None] = mapped_column(String(20), default="none")
    followup_count: Mapped[int | None] = mapped_column(Integer, default=0)
    followed_up_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    followup_draft_id: Mapped[str | None] = mapped_column(String(100))
    followup_to: Mapped[str | None] = mapped_column(String(320))
    followup_text: Mapped[str | None] = mapped_column(Text)
    followup_note: Mapped[str | None] = mapped_column(String(500))

    user: Mapped[User] = relationship(back_populates="applications")
    emails: Mapped[list["Email"]] = relationship(back_populates="application")


class Email(Base):
    __tablename__ = "emails"
    __table_args__ = (UniqueConstraint("user_id", "gmail_id", name="uq_email_gmail_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"))

    gmail_id: Mapped[str] = mapped_column(String(100))
    thread_id: Mapped[str] = mapped_column(String(100))
    message_id_header: Mapped[str | None] = mapped_column(String(500))
    sender: Mapped[str] = mapped_column(String(500))
    subject: Mapped[str] = mapped_column(String(1000), default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    received_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    # Classifier output
    category: Mapped[str] = mapped_column(String(30), default="unclassified")
    company: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200))
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    summary: Mapped[str | None] = mapped_column(Text)
    suspicious: Mapped[bool] = mapped_column(default=False)
    # True when the free pre-filter skipped this email (the AI never saw it).
    prefiltered: Mapped[bool] = mapped_column(default=False, server_default=sa_false())

    # Draft reply
    draft_text: Mapped[str | None] = mapped_column(Text)
    gmail_draft_id: Mapped[str | None] = mapped_column(String(100))

    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    user: Mapped[User] = relationship(back_populates="emails")
    application: Mapped[Application | None] = relationship(back_populates="emails")


class Event(Base):
    """Something dated: an interview, an assessment deadline, or a manual reminder."""

    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("user_id", "email_id", name="uq_event_email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"))
    email_id: Mapped[int | None] = mapped_column(ForeignKey("emails.id", ondelete="SET NULL"))
    # interview | assessment | deadline | other
    kind: Mapped[str] = mapped_column(String(20), default="other")
    title: Mapped[str] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(UTCDateTime())
    ends_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    all_day: Mapped[bool] = mapped_column(default=False)
    done: Mapped[bool] = mapped_column(default=False)
    source: Mapped[str] = mapped_column(String(10), default="email")  # email | manual
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class LLMUsage(Base):
    """One AI call: what it was for and how many tokens it used."""

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    purpose: Mapped[str] = mapped_column(String(30))  # classify | followup | cover_letter | reply
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)


class Resume(Base):
    """The user's resume PDF. Kept in the database because hosting platforms
    wipe local files on every deploy (and the database is backed up)."""

    __tablename__ = "resumes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class ApiToken(Base):
    """Personal access token for the browser extension. Only a SHA-256 hash is
    stored; the token itself is shown once, when it's created."""

    __tablename__ = "api_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(16))  # first characters, to tell tokens apart
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
