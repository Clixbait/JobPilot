"""Numbers for the Insights panel, computed from the tracker and linked emails."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, Email, User
from app.services.events import local_tz
from app.services.followups import followup_days
from app.services.sources import SOURCES

RESPONDED = {"assessment", "interview", "offer", "rejected"}
RESPONSE_CATEGORIES = {"assessment", "interview", "offer", "rejection"}
WEEKS = 12


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def compute(db: Session, user: User, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    tz = local_tz()
    apps = [a for a in db.scalars(select(Application).where(Application.user_id == user.id)) if a.status != "lead"]

    emails_by_app: dict[int, list[Email]] = defaultdict(list)
    for e in db.scalars(select(Email).where(Email.user_id == user.id, Email.application_id.is_not(None))):
        if e.received_at:
            emails_by_app[e.application_id].append(e)

    def applied_at(a: Application) -> datetime:
        """When the application went in: the earliest linked email, else when it was added."""
        dates = [_aware(e.received_at) for e in emails_by_app[a.id]] + [_aware(a.created_at)]
        return min(dates)

    followed = lambda a: a.followup_status == "sent" or a.status == "followed_up"  # noqa: E731

    # --- applications per week (Monday-start, local time) ---------------------
    this_monday = now.astimezone(tz).date() - timedelta(days=now.astimezone(tz).weekday())
    week_starts = [this_monday - timedelta(weeks=i) for i in range(WEEKS - 1, -1, -1)]
    per_week = {w: 0 for w in week_starts}
    for a in apps:
        d = applied_at(a).astimezone(tz).date()
        monday = d - timedelta(days=d.weekday())
        if monday in per_week:
            per_week[monday] += 1
    weekly = [{"week_start": w.isoformat(), "count": per_week[w]} for w in week_starts]

    # --- funnel ----------------------------------------------------------------
    total = len(apps)
    funnel = [
        {"stage": "Applied", "count": total},
        {"stage": "Followed up", "count": sum(1 for a in apps if followed(a))},
        {"stage": "Got a response", "count": sum(1 for a in apps if a.status in RESPONDED)},
        {"stage": "Interview", "count": sum(1 for a in apps if a.status in ("interview", "offer"))},
        {"stage": "Offer", "count": sum(1 for a in apps if a.status == "offer")},
    ]

    # --- response rate by source -------------------------------------------------
    by_source = []
    for key, label in SOURCES.items():
        group = [a for a in apps if (a.source or "other") == key]
        if not group:
            continue
        responded = sum(1 for a in group if a.status in RESPONDED)
        by_source.append({
            "source": key, "label": label, "applications": len(group), "responses": responded,
            "interviews": sum(1 for a in group if a.status in ("interview", "offer")),
            "response_rate": _rate(responded, len(group)),
        })
    by_source.sort(key=lambda r: (r["response_rate"] is None, -(r["response_rate"] or 0), -r["applications"]))

    # --- does following up help? ---------------------------------------------------
    # Only applications old enough to have been followed up, so new ones don't drag
    # the "not followed up" rate down.
    cutoff = now - timedelta(days=followup_days(user))
    mature = [a for a in apps if applied_at(a) <= cutoff]
    with_fu = [a for a in mature if followed(a)]
    without_fu = [a for a in mature if not followed(a)]
    followup_effect = {
        "with_followup": {"applications": len(with_fu), "responses": sum(a.status in RESPONDED for a in with_fu),
                          "response_rate": _rate(sum(a.status in RESPONDED for a in with_fu), len(with_fu))},
        "without_followup": {"applications": len(without_fu), "responses": sum(a.status in RESPONDED for a in without_fu),
                             "response_rate": _rate(sum(a.status in RESPONDED for a in without_fu), len(without_fu))},
    }

    # --- how long companies take to reply ----------------------------------------------
    waits = []
    for a in apps:
        replies = [_aware(e.received_at) for e in emails_by_app[a.id] if e.category in RESPONSE_CATEGORIES]
        if replies:
            days = (min(replies) - applied_at(a)).total_seconds() / 86400
            if days >= 0:
                waits.append(days)
    reply_time = {"median_days": round(median(waits), 1) if waits else None, "sample": len(waits)}

    return {
        "total": total,
        "weekly": weekly,
        "funnel": funnel,
        "by_source": by_source,
        "followup_effect": followup_effect,
        "reply_time": reply_time,
    }
