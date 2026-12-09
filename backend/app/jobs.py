"""Run slow per-user work (sync, follow-ups, rescans) in the background.

The web request just starts the job and returns; the dashboard polls for the
result. That keeps requests well under proxy timeouts (Vercel gives the backend
120 s) however many emails a sync has to get through. A per-user lock stops a
manual job and the scheduler from working on the same user at once.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import User
from app.services.gmail import GmailReconnectRequired
from app.services.llm import LLMError

log = logging.getLogger("jobpilot.jobs")

_user_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


def user_lock(user_id: int) -> threading.Lock:
    with _locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


@dataclass
class Job:
    kind: str
    status: str = "running"  # running | done | error
    result: Any = None
    error: str | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    finished_at: datetime | None = None


_jobs: dict[tuple[int, str], Job] = {}
_jobs_guard = threading.Lock()


def get(user_id: int, kind: str) -> Job | None:
    with _jobs_guard:
        return _jobs.get((user_id, kind))


def start(user_id: int, kind: str, work: Callable[[Session, User], Any]) -> Job:
    """Start `work(db, user)` in a thread, unless that job is already running."""
    with _jobs_guard:
        current = _jobs.get((user_id, kind))
        if current and current.status == "running":
            return current
        job = _jobs[(user_id, kind)] = Job(kind=kind)

    def run() -> None:
        with user_lock(user_id), SessionLocal() as db:
            try:
                user = db.get(User, user_id)
                job.result = work(db, user)
                job.status = "done"
            except GmailReconnectRequired:
                job.status, job.error = "error", "gmail_reconnect"
            except LLMError as exc:
                db.rollback()
                job.status, job.error = "error", f"AI error: {exc}"
            except Exception as exc:  # noqa: BLE001 - report anything to the dashboard
                db.rollback()
                log.exception("job %s for user %s failed", kind, user_id)
                job.status, job.error = "error", f"Something went wrong: {type(exc).__name__}"
            finally:
                job.finished_at = datetime.now(timezone.utc)

    threading.Thread(target=run, name=f"job-{kind}-{user_id}", daemon=True).start()
    return job
