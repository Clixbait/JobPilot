from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str | None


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
    last_activity: datetime
    created_at: datetime


class ApplicationUpdate(BaseModel):
    status: str


class DraftRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=300)


class SyncResult(BaseModel):
    fetched: int
    new: int
    job_related: int
    applications_touched: int


class Stats(BaseModel):
    total_applications: int
    by_status: dict[str, int]
    response_rate: float
    interview_rate: float
