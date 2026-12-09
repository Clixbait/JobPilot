"""Background job: every N minutes, sync each user's inbox, then run follow-ups."""

import logging

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import User
from app.jobs import user_lock
from app.services import demo, gmail
from app.services.gmail import GmailReconnectRequired
from app.services.followups import reconcile_drafts, run_followups
from app.services.llm import LLMError
from app.services.sync import sync_user

log = logging.getLogger("jobpilot.scheduler")


def run_cycle() -> None:
    db = SessionLocal()
    try:
        users = db.scalars(
            select(User).where(User.encrypted_refresh_token.is_not(None), User.gmail_needs_reconnect.is_(False))
        ).all()
        for user in users:
            lock = user_lock(user.id)
            if not lock.acquire(blocking=False):
                log.info("user=%s busy with a manual job, skipping this cycle", user.id)
                continue
            try:
                stats = sync_user(db, user)
                creds = gmail.credentials_for(user, db)
                reconcile_drafts(db, user, creds)
                result = run_followups(db, user, creds)
                log.info(
                    "user=%s synced new=%s job=%s | follow-ups due=%s drafted=%s sent=%s needs_contact=%s failed=%s",
                    user.id, stats.new, stats.job_related, result.due, result.drafted,
                    result.sent, result.needs_contact, result.failed,
                )
            except LLMError as exc:
                db.rollback()
                log.warning("user=%s AI error, will retry next cycle: %s", user.id, exc)
            except GmailReconnectRequired:
                log.info("user=%s needs to reconnect Gmail", user.id)
            except Exception:  # keep the scheduler alive for other users
                db.rollback()
                log.exception("user=%s cycle failed", user.id)
            finally:
                lock.release()
    finally:
        db.close()


def check_sent_cycle() -> None:
    """Light job: just look for follow-ups the user has sent from Gmail."""
    db = SessionLocal()
    try:
        for user in db.scalars(
            select(User).where(User.encrypted_refresh_token.is_not(None), User.gmail_needs_reconnect.is_(False))
        ).all():
            lock = user_lock(user.id)
            if not lock.acquire(blocking=False):
                continue
            try:
                moved = reconcile_drafts(db, user, gmail.credentials_for(user, db))
                if moved:
                    log.info("user=%s moved %s application(s) to Followed up", user.id, moved)
            except GmailReconnectRequired:
                pass
            except Exception:
                db.rollback()
                log.exception("user=%s sent-check failed", user.id)
            finally:
                lock.release()
    finally:
        db.close()


def cleanup_demo_cycle() -> None:
    db = SessionLocal()
    try:
        removed = demo.cleanup(db)
        if removed:
            log.info("deleted %s expired demo account(s)", removed)
    except Exception:
        db.rollback()
        log.exception("demo cleanup failed")
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler | None:
    settings = get_settings()
    if not settings.scheduler_enabled:
        return None
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        run_cycle,
        "interval",
        minutes=settings.scheduler_interval_minutes,
        id="sync_and_followups",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        check_sent_cycle,
        "interval",
        minutes=settings.sent_check_interval_minutes,
        id="check_sent",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(cleanup_demo_cycle, "interval", hours=1, id="demo_cleanup", max_instances=1, coalesce=True)
    scheduler.start()
    log.info("Scheduler started: every %s min", settings.scheduler_interval_minutes)
    return scheduler
