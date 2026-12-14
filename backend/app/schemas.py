from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str | None
    gmail_needs_reconnect: bool = False
    is_demo: bool = False


class UserUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class EmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sender: str
    subject: str
    snippet: str
    received_at: datetime | None
    category: str
    company: str | None
    role: str | None
    confidence: float
    summary: str | None
    suspicious: bool
    application_id: int | None
    draft_text: str | None
    gmail_draft_id: str | None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company: str
    role: str
    status: str
    source: str | None = None
    last_activity: datetime
    created_at: datetime
    contact_email: str | None = None
    contact_source: str | None = None
    job_description: str | None = None
    job_url: str | None = None
    location: str | None = None
    followup_status: str | None = None
    followup_count: int | None = None
    followed_up_at: datetime | None = None
    followup_to: str | None = None
    followup_text: str | None = None
    followup_note: str | None = None
    followup_due_at: datetime | None = None  # filled in by the router
    followups_enabled: bool = True  # False when follow-ups are off for this source


class ApplicationUpdate(BaseModel):
    status: str | None = None
    source: str | None = None
    contact_email: str | None = Field(default=None, max_length=320)
    job_description: str | None = Field(default=None, max_length=15000)


class ApplicationCreate(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(default="Unknown role", min_length=1, max_length=200)
    applied_on: datetime | None = None
    source: str = "company"
    contact_email: str | None = Field(default=None, max_length=320)
    job_description: str | None = Field(default=None, max_length=15000)


class SettingsOut(BaseModel):
    name: str | None
    email: str
    followup_days: int
    followup_auto_send: bool
    about_me: str | None
    has_resume: bool
    resume_filename: str | None
    contact_lookup_enabled: bool
    scheduler_enabled: bool
    scheduler_interval_minutes: int
    followup_off_sources: list[str]
    sources: dict[str, str]
    prefilter_enabled: bool
    ai_usage: dict


class SettingsUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    followup_days: int | None = Field(default=None, ge=1, le=60)
    followup_auto_send: bool | None = None
    about_me: str | None = Field(default=None, max_length=1500)
    followup_off_sources: list[str] | None = None
    prefilter_enabled: bool | None = None


class FollowupRunOut(BaseModel):
    due: int
    drafted: int
    sent: int
    needs_contact: int
    failed: int
    details: list[str]


class DraftRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=300)


class SyncResult(BaseModel):
    fetched: int
    new: int
    job_related: int
    applications_touched: int
    skipped: int = 0
    ai_checked: int = 0


class Stats(BaseModel):
    total_applications: int
    by_status: dict[str, int]
    response_rate: float
    interview_rate: float
