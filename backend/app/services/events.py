"""Interview times and deadlines pulled out of emails, plus the Upcoming agenda."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Application, Email, Event, User
from app.services.classifier import EventInfo


def local_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def parse_local(value: str) -> tuple[datetime, bool]:
    """'2026-12-09T14:30' or '2026-12-09' (local time) -> (aware datetime, all_day)."""
    tz = local_tz()
    if "T" in value:
        return datetime.fromisoformat(value).replace(tzinfo=tz), False
    return datetime.combine(date.fromisoformat(value), time(9, 0), tzinfo=tz), True


def save_email_event(db: Session, email: Email, info: EventInfo | None) -> Event | None:
    """Store the event an email mentions (once per email)."""
    if info is None:
        return None
    if db.scalar(select(Event).where(Event.user_id == email.user_id, Event.email_id == email.id)):
        return None
    try:
        starts_at, all_day = parse_local(info.start)
        ends_at = parse_local(info.end)[0] if info.end and not all_day else None
    except ValueError:
        return None
    # Ignore nonsense dates (model mistakes): more than a week before the email, or years out.
    sent = _aware(email.received_at) if email.received_at else datetime.now(timezone.utc)
    if not (sent - timedelta(days=7) <= starts_at <= sent + timedelta(days=365)):
        return None
    event = Event(
        user_id=email.user_id,
        application_id=email.application_id,
        email_id=email.id,
        kind=info.kind,
        title=info.title.strip()[:200],
        starts_at=starts_at,
        ends_at=ends_at if ends_at and ends_at > starts_at else None,
        all_day=all_day,
        source="email",
    )
    db.add(event)
    db.flush()
    return event


def google_calendar_url(*, title: str, starts_at: datetime, ends_at: datetime | None, all_day: bool, details: str) -> str:
    """A 'create event' link that opens Google Calendar pre-filled (no API access needed)."""
    if all_day:
        day = starts_at.astimezone(local_tz()).date()
        dates = f"{day:%Y%m%d}/{day + timedelta(days=1):%Y%m%d}"
    else:
        end = ends_at or starts_at + timedelta(hours=1)
        fmt = "%Y%m%dT%H%M%SZ"
        dates = f"{starts_at.astimezone(timezone.utc):{fmt}}/{end.astimezone(timezone.utc):{fmt}}"
    params = {"action": "TEMPLATE", "text": title, "dates": dates, "details": details}
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


@dataclass
class AgendaItem:
    key: str
    kind: str  # interview | assessment | deadline | other | followup | followup_batch | send_draft
    title: str
    company: str | None
    application_id: int | None
    event_id: int | None
    starts_at: datetime
    all_day: bool
    overdue: bool
    calendar_url: str | None


FOLLOWUP_FOLD_AT = 3


def agenda(db: Session, user: User, *, now: datetime | None = None, days_ahead: int = 60) -> list[AgendaItem]:
    from app.services.followups import followups_enabled_for, due_date  # avoid import cycle

    now = now or datetime.now(timezone.utc)
    tz = local_tz()
    start_of_today = datetime.combine(now.astimezone(tz).date(), time(0, 0), tzinfo=tz)
    items: list[AgendaItem] = []
    apps = {a.id: a for a in db.scalars(select(Application).where(Application.user_id == user.id))}

    events = db.scalars(
        select(Event).where(
            Event.user_id == user.id,
            Event.done.is_(False),
            Event.starts_at >= start_of_today - timedelta(days=3),
            Event.starts_at <= now + timedelta(days=days_ahead),
        )
    ).all()
    for e in events:
        app = apps.get(e.application_id) if e.application_id else None
        starts = _aware(e.starts_at)
        overdue = (starts.astimezone(tz).date() < now.astimezone(tz).date()) if e.all_day else starts < now
        # Past interviews just drop off; past deadlines stay (flagged) for a few days.
        if overdue and e.kind == "interview":
            continue
        items.append(AgendaItem(
            key=f"e{e.id}", kind=e.kind, title=e.title, company=app.company if app else None,
            application_id=e.application_id, event_id=e.id, starts_at=starts, all_day=e.all_day,
            overdue=overdue,
            calendar_url=google_calendar_url(
                title=e.title, starts_at=starts, ends_at=_aware(e.ends_at) if e.ends_at else None,
                all_day=e.all_day, details=f"Added from JobPilot{f' - {app.company}, {app.role}' if app else ''}",
            ),
        ))

    week_ahead = now + timedelta(days=7)
    followups: list[AgendaItem] = []
    for app in apps.values():
        if app.followup_status == "drafted":
            items.append(AgendaItem(
                key=f"d{app.id}", kind="send_draft", title="Send follow-up draft from Gmail", company=app.company,
                application_id=app.id, event_id=None, starts_at=_aware(app.followed_up_at or now), all_day=True,
                overdue=False, calendar_url=None,
            ))
        elif (
            app.status == "applied" and not app.followup_count and (app.followup_status or "none") == "none"
            and followups_enabled_for(app, user)
        ):
            due = due_date(app, user)
            if due <= week_ahead:
                followups.append(AgendaItem(
                    key=f"f{app.id}", kind="followup", title="Follow-up due", company=app.company,
                    application_id=app.id, event_id=None, starts_at=due, all_day=True,
                    overdue=due < now, calendar_url=None,
                ))

    # A long list of follow-ups would bury interviews and deadlines, so fold them
    # into one row once there are more than a few.
    if len(followups) > FOLLOWUP_FOLD_AT:
        followups.sort(key=lambda i: i.starts_at)
        names = [f.company for f in followups if f.company]
        more = len(names) - 3
        items.append(AgendaItem(
            key="followups", kind="followup_batch", title=f"{len(followups)} follow-ups due",
            company=", ".join(names[:3]) + (f" +{more} more" if more > 0 else ""),
            application_id=None, event_id=None, starts_at=followups[0].starts_at, all_day=True,
            overdue=any(f.overdue for f in followups), calendar_url=None,
        ))
    else:
        items.extend(followups)

    items.sort(key=lambda i: (not i.overdue, i.starts_at))
    return items
