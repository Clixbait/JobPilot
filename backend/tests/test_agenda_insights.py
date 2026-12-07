from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Application, Email, Event, User
from app.services.classifier import EventInfo, classify_email
from app.services.events import agenda, google_calendar_url, parse_local, save_email_event
from app.services.insights import compute

SYD = ZoneInfo("Australia/Sydney")
NOW = datetime(2026, 12, 10, 1, 0, tzinfo=timezone.utc)  # Thu 10 Dec, 12pm in Sydney


@pytest.fixture
def db(tmp_path):
    # A real SQLite file, to catch timezone round-trip problems.
    engine = create_engine(f"sqlite:///{tmp_path/'t.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=True)()
    session.add(User(email="chris@example.com", name="Chris", followup_days=3))
    session.commit()
    yield session
    session.close()


def uid(db):
    return db.query(User).one().id


# --- timezones -----------------------------------------------------------------


def test_datetimes_survive_sqlite_with_correct_timezone(db):
    syd_time = datetime(2026, 12, 14, 14, 30, tzinfo=SYD)
    db.add(Event(user_id=uid(db), kind="interview", title="Interview", starts_at=syd_time))
    db.commit()
    db.expire_all()
    got = db.query(Event).one().starts_at
    assert got.tzinfo is not None
    assert got == syd_time  # same instant
    assert got.astimezone(SYD).hour == 14


def test_parse_local():
    dt, all_day = parse_local("2026-12-14T14:30")
    assert (dt.hour, dt.utcoffset(), all_day) == (14, timedelta(hours=11), False)
    day, all_day = parse_local("2026-12-14")
    assert all_day and day.date().isoformat() == "2026-12-14"


# --- extraction ------------------------------------------------------------------


def fake(response):
    return lambda system, user, **kw: response


def test_classifier_extracts_event_and_passes_sent_date():
    seen = {}

    def spy(system, user, **kw):
        seen["user"] = user
        return ('{"category": "interview", "company": "Canva", "confidence": 0.9, "event": '
                '{"kind": "interview", "title": "Interview with Canva", "start": "2026-12-14T14:30", "end": "2026-12-14T15:15"}}')

    r = classify_email("hr@canva.com", "Interview", "See you Monday 2:30pm", received_at=NOW, complete=spy)
    assert r.category == "interview" and r.event.start == "2026-12-14T14:30"
    assert "Sent: Thursday 10 December 2026" in seen["user"]


def test_bad_event_does_not_lose_classification():
    r = classify_email("a@b.com", "x", "y", complete=fake(
        '{"category": "assessment", "company": "Xero", "event": {"kind": "party", "title": "x", "start": "next week"}}'))
    assert r.category == "assessment" and r.company == "Xero" and r.event is None


def make_email(db, **kw):
    e = Email(user_id=uid(db), gmail_id=kw.pop("gid", "g1"), thread_id="t", sender="hr@x.com",
              received_at=kw.pop("received_at", NOW), category=kw.pop("category", "interview"), **kw)
    db.add(e)
    db.flush()
    return e


def test_save_email_event_once_and_sanity_checks(db):
    email = make_email(db)
    info = EventInfo(kind="interview", title="Interview", start="2026-12-14T14:30")
    assert save_email_event(db, email, info) is not None
    assert save_email_event(db, email, info) is None  # no duplicates
    old = make_email(db, gid="g2")
    assert save_email_event(db, old, EventInfo(kind="deadline", title="x", start="2025-01-01")) is None
    assert db.query(Event).count() == 1


def test_calendar_url():
    url = google_calendar_url(title="Interview", starts_at=datetime(2026, 12, 14, 14, 30, tzinfo=SYD),
                              ends_at=None, all_day=False, details="JobPilot")
    q = parse_qs(urlparse(url).query)
    assert q["action"] == ["TEMPLATE"] and q["dates"] == ["20261214T033000Z/20261214T043000Z"]
    day = google_calendar_url(title="Due", starts_at=datetime(2026, 12, 14, 9, tzinfo=SYD), ends_at=None,
                              all_day=True, details="")
    assert parse_qs(urlparse(day).query)["dates"] == ["20261214/20261215"]


# --- agenda ------------------------------------------------------------------------


def test_agenda_mixes_events_followups_and_drafts(db):
    u = uid(db)
    app = Application(user_id=u, company="Canva", role="Grad", status="interview", source="company",
                      last_activity=NOW - timedelta(days=1))
    due = Application(user_id=u, company="Xero", role="Intern", status="applied", source="company",
                      last_activity=NOW - timedelta(days=5), followup_status="none", followup_count=0)
    seek = Application(user_id=u, company="SeekCo", role="Dev", status="applied", source="seek",
                       last_activity=NOW - timedelta(days=5), followup_status="none", followup_count=0)
    draft = Application(user_id=u, company="Atlassian", role="Grad", status="applied", source="company",
                        last_activity=NOW - timedelta(days=5), followup_status="drafted", followup_count=1,
                        followed_up_at=NOW)
    db.add_all([app, due, seek, draft])
    db.flush()
    db.add_all([
        Event(user_id=u, application_id=app.id, kind="interview", title="Interview", starts_at=NOW + timedelta(days=4)),
        Event(user_id=u, kind="interview", title="Past interview", starts_at=NOW - timedelta(days=1)),
        Event(user_id=u, kind="assessment", title="HackerRank", starts_at=NOW - timedelta(days=1), all_day=True),
        Event(user_id=u, kind="other", title="Done thing", starts_at=NOW + timedelta(days=1), done=True),
    ])
    db.commit()
    items = agenda(db, db.query(User).one(), now=NOW)
    titles = [(i.kind, i.company or i.title, i.overdue) for i in items]
    assert ("assessment", "HackerRank", True) in titles  # overdue deadlines stay, first
    assert titles[0][2] is True
    assert ("interview", "Canva", False) in titles
    assert ("followup", "Xero", True) in titles
    assert ("send_draft", "Atlassian", False) in titles
    assert not any(t[1] in ("Past interview", "Done thing", "SeekCo") for t in titles)
    assert next(i for i in items if i.company == "Canva").calendar_url.startswith("https://calendar.google.com/")


# --- insights ------------------------------------------------------------------------


def test_insights(db):
    u = uid(db)
    rows = [
        ("A", "seek", "applied", 20, None), ("B", "seek", "rejected", 20, None),
        ("C", "linkedin", "interview", 15, "sent"), ("D", "linkedin", "followed_up", 10, "sent"),
        ("E", "company", "applied", 1, None), ("L", "linkedin", "lead", 2, None),
    ]
    for company, src, status, days, fu in rows:
        db.add(Application(user_id=u, company=company, role="r", status=status, source=src,
                           last_activity=NOW - timedelta(days=days), created_at=NOW - timedelta(days=days),
                           followup_status=fu or "none"))
    db.flush()
    c = db.query(Application).filter_by(company="C").one()
    db.add(Email(user_id=u, application_id=c.id, gmail_id="x", thread_id="t", sender="a@b.c",
                 category="interview", received_at=NOW - timedelta(days=11)))
    db.commit()

    r = compute(db, db.query(User).one(), now=NOW)
    assert r["total"] == 5  # leads excluded
    assert len(r["weekly"]) == 12 and sum(w["count"] for w in r["weekly"]) == 5
    assert [f["count"] for f in r["funnel"]] == [5, 2, 2, 1, 0]
    seek = next(s for s in r["by_source"] if s["source"] == "seek")
    assert seek["applications"] == 2 and seek["response_rate"] == 0.5
    fe = r["followup_effect"]
    assert fe["with_followup"]["applications"] == 2 and fe["with_followup"]["response_rate"] == 0.5
    assert fe["without_followup"]["applications"] == 2  # E is too new to count
    assert r["reply_time"] == {"median_days": 4.0, "sample": 1}


def test_many_followups_fold_into_one_row(db):
    u = uid(db)
    for i in range(6):
        db.add(Application(user_id=u, company=f"Co{i}", role="r", status="applied", source="company",
                           last_activity=NOW - timedelta(days=5 + i), followup_status="none", followup_count=0))
    db.add(Event(user_id=u, kind="interview", title="Interview", starts_at=NOW + timedelta(days=1)))
    db.commit()
    items = agenda(db, db.query(User).one(), now=NOW)
    batch = [i for i in items if i.kind == "followup_batch"]
    assert len(batch) == 1 and batch[0].title == "6 follow-ups due" and "+3 more" in batch[0].company
    assert not any(i.kind == "followup" for i in items)
    assert any(i.kind == "interview" for i in items)
