"""Record how many AI tokens each user's activity uses.

`llm.complete` calls `record()`; the row is saved with whatever database
session next commits, so no extra transaction (or SQLite lock) is needed.
"""

import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from app.models import LLMUsage

_user: ContextVar[int | None] = ContextVar("usage_user", default=None)
_pending: list[LLMUsage] = []
_lock = threading.Lock()


@contextmanager
def for_user(user_id: int | None):
    """Attribute AI calls made inside this block to a user."""
    token = _user.set(user_id)
    try:
        yield
    finally:
        _user.reset(token)


def check_daily_limit() -> None:
    """Raise LLMError when the current user has hit their daily AI call limit."""
    from app.config import get_settings
    from app.db import SessionLocal
    from app.services.llm import LLMError

    limit = get_settings().ai_daily_call_limit
    user_id = _user.get()
    if not limit or user_id is None:
        return
    since = datetime.now(timezone.utc) - timedelta(days=1)
    with SessionLocal() as db:
        used = db.scalar(
            select(func.count(LLMUsage.id)).where(LLMUsage.user_id == user_id, LLMUsage.created_at >= since)
        ) or 0
    with _lock:
        used += sum(1 for r in _pending if r.user_id == user_id)
    if used >= limit:
        raise LLMError(f"Daily AI limit reached ({limit} calls in 24 hours). It frees up gradually over the next day.")


def record(*, purpose: str, model: str, input_tokens: int, output_tokens: int) -> None:
    row = LLMUsage(
        user_id=_user.get(), purpose=purpose[:30], model=model[:100],
        input_tokens=int(input_tokens or 0), output_tokens=int(output_tokens or 0),
    )
    with _lock:
        _pending.append(row)


@event.listens_for(Session, "before_commit")
def _save_pending(session: Session) -> None:
    with _lock:
        rows = _pending[:]
        _pending.clear()
    if rows:
        session.add_all(rows)


def month_summary(db: Session, user_id: int, tz) -> dict:
    now = datetime.now(tz)
    start = datetime.combine(now.date().replace(day=1), time(0, 0), tzinfo=tz).astimezone(timezone.utc)
    rows = db.execute(
        select(
            LLMUsage.purpose,
            func.count(LLMUsage.id),
            func.coalesce(func.sum(LLMUsage.input_tokens), 0),
            func.coalesce(func.sum(LLMUsage.output_tokens), 0),
        )
        .where(LLMUsage.user_id == user_id, LLMUsage.created_at >= start)
        .group_by(LLMUsage.purpose)
    ).all()
    by_purpose = {p: {"calls": c, "input_tokens": i, "output_tokens": o} for p, c, i, o in rows}
    return {
        "since": start.isoformat(),
        "calls": sum(v["calls"] for v in by_purpose.values()),
        "input_tokens": sum(v["input_tokens"] for v in by_purpose.values()),
        "output_tokens": sum(v["output_tokens"] for v in by_purpose.values()),
        "by_purpose": by_purpose,
    }
