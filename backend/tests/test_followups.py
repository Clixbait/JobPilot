from datetime import datetime, timedelta, timezone

import pytest
from pypdf import PdfReader
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import Application, Email, User
from app.schema_upgrade import upgrade_schema
from app.services.contacts import LookupResult, is_usable_reply_address, pick_best_generic
from app.services.documents import cover_letter_pdf, extract_pdf_text
from app.services.followups import FollowupDeps, due_applications, follow_up, is_due, run_followups
from app.services.tracker import link_email_to_application

NOW = datetime(2026, 12, 10, tzinfo=timezone.utc)


# --- contacts ----------------------------------------------------------------


@pytest.mark.parametrize(
    "sender,ok",
    [
        ("Sarah Lee <sarah.lee@atlassian.com>", True),
        ("careers@canva.com", True),
        ("Atlassian <no-reply@atlassian.com>", False),
        ("noreply@company.com", False),
        ("Workday <atlassian@myworkday.com>", False),
        ("jobs@hire.lever.co", False),
        ("notifications@greenhouse.io", False),
        ("not an email", False),
    ],
)
def test_usable_reply_address(sender, ok):
    assert is_usable_reply_address(sender) is ok


def test_pick_best_generic_prefers_careers_over_info():
    emails = [
        {"value": "info@acme.com", "type": "generic", "confidence": 99},
        {"value": "jane@acme.com", "type": "personal", "confidence": 95},
        {"value": "careers@acme.com", "type": "generic", "confidence": 80},
        {"value": "noreply@acme.com", "type": "generic", "confidence": 99},
    ]
    assert pick_best_generic(emails)["value"] == "careers@acme.com"


def test_pick_best_generic_falls_back_and_ignores_personal():
    emails = [
        {"value": "jane@acme.com", "type": "personal", "confidence": 95},
        {"value": "contact@acme.com", "type": "generic", "confidence": 70},
    ]
    assert pick_best_generic(emails)["value"] == "contact@acme.com"
    assert pick_best_generic([{"value": "jane@acme.com", "type": "personal"}]) is None


# --- documents ---------------------------------------------------------------


def test_cover_letter_pdf_handles_smart_quotes():
    pdf = cover_letter_pdf(
        text="Dear Hiring Team,\n\nI’m excited — really “excited”.\n\nKind regards,\nChris",
        user_name="Chris Cherian",
        user_email="chris@example.com",
    )
    assert pdf.startswith(b"%PDF")
    assert "excited" in extract_pdf_text(pdf)


# --- schema upgrade ----------------------------------------------------------


def test_upgrade_adds_missing_columns_to_old_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with engine.begin() as conn:  # the v0.1 applications table
        conn.execute(text(
            "CREATE TABLE applications (id INTEGER PRIMARY KEY, user_id INTEGER, company VARCHAR(200),"
            " role VARCHAR(200), status VARCHAR(30), last_activity DATETIME, created_at DATETIME)"
        ))
        conn.execute(text("INSERT INTO applications (user_id, company, role, status) VALUES (1,'Canva','Grad','applied')"))
    added = upgrade_schema(engine)
    assert "applications.contact_email" in added
    cols = {c["name"] for c in inspect(engine).get_columns("applications")}
    assert {"followup_status", "thread_id", "job_description"} <= cols
    with engine.connect() as conn:
        assert conn.execute(text("SELECT company FROM applications")).scalar() == "Canva"
    assert upgrade_schema(engine) == []  # idempotent


# --- follow-up engine --------------------------------------------------------


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    session.add(User(email="chris@example.com", name="Chris Cherian", resume_text="Python, React, UTS"))
    session.commit()
    yield session
    session.close()


def user_of(db):
    return db.query(User).one()


def add_app(db, **kw):
    defaults = dict(
        user_id=user_of(db).id, company="Canva", role="Graduate Engineer", status="applied",
        last_activity=NOW - timedelta(days=4), followup_status="none", followup_count=0,
    )
    app = Application(**{**defaults, **kw})
    db.add(app)
    db.commit()
    return app


class FakeGmail:
    def __init__(self):
        self.drafts, self.sent = [], []

    def create_draft(self, creds, **kw):
        self.drafts.append(kw)
        return f"draft-{len(self.drafts)}"

    def send_draft(self, creds, draft_id):
        self.sent.append(draft_id)
        return "msg-1"


def make_deps(fake, *, lookup=None, resume=b"%PDF-fake-resume"):
    def llm(system, user, **kw):
        return "Dear Hiring Team,\nFollowing up. See https://evil.example\nKind regards,\nChris"

    return FollowupDeps(
        complete=llm,
        lookup=lookup or (lambda company: None),
        create_draft=fake.create_draft,
        send_draft=fake.send_draft,
        load_resume=lambda db, uid: resume,
    )


def test_is_due_rules():
    app = Application(status="applied", last_activity=NOW - timedelta(days=3), followup_count=0, followup_status="none")
    assert is_due(app, days=3, max_count=1, now=NOW)
    assert not is_due(app, days=4, max_count=1, now=NOW)
    app.followup_count = 1
    assert not is_due(app, days=3, max_count=1, now=NOW)
    app.followup_count, app.status = 0, "interview"
    assert not is_due(app, days=3, max_count=1, now=NOW)


def test_due_applications_filters(db):
    add_app(db, company="Due Co")
    add_app(db, company="Too Recent", last_activity=NOW - timedelta(days=1))
    add_app(db, company="Interviewing", status="interview")
    add_app(db, company="Already", followup_count=1)
    import app.services.followups as f

    due = f.due_applications(db, user_of(db), now=NOW)
    assert [a.company for a in due] == ["Due Co"]


def test_followup_in_thread_when_real_contact(db):
    app = add_app(
        db, contact_email="sarah@canva.com", contact_source="thread", thread_id="t1",
        last_message_id="<m1@canva.com>", last_subject="Your application",
    )
    fake = FakeGmail()
    status = follow_up(db, user_of(db), app, creds=None, deps=make_deps(fake), now=NOW)

    assert status == "drafted" and not fake.sent
    d = fake.drafts[0]
    assert d["to"] == "sarah@canva.com" and d["thread_id"] == "t1"
    assert d["subject"] == "Re: Your application"
    assert d["attachments"] == []
    assert "evil.example" not in d["body"]
    assert app.followup_count == 1 and app.followed_up_at == NOW


def test_followup_noreply_uses_lookup_and_attaches_resume_and_cl(db):
    app = add_app(db, thread_id="t2")  # e.g. confirmation came from no-reply, so no contact
    fake = FakeGmail()
    deps = make_deps(fake, lookup=lambda c: LookupResult("careers@canva.com", "canva.com", 90))
    status = follow_up(db, user_of(db), app, creds=None, deps=deps, now=NOW)

    assert status == "drafted"
    d = fake.drafts[0]
    assert d["to"] == "careers@canva.com"
    assert d["thread_id"] is None  # fresh email, not a reply to the no-reply thread
    names = [a.filename for a in d["attachments"]]
    assert names == ["Chris_Cherian_Resume.pdf", "Chris_Cherian_Cover_Letter_Canva.pdf"]
    assert d["attachments"][1].data.startswith(b"%PDF")
    assert app.contact_source == "lookup"


def test_followup_auto_send(db):
    user = user_of(db)
    user.followup_auto_send = True
    app = add_app(db, contact_email="sarah@canva.com", contact_source="thread", thread_id="t1")
    fake = FakeGmail()
    assert follow_up(db, user, app, creds=None, deps=make_deps(fake), now=NOW) == "sent"
    assert fake.sent == ["draft-1"]


def test_followup_needs_contact_when_lookup_fails(db):
    app = add_app(db)
    fake = FakeGmail()
    assert follow_up(db, user_of(db), app, creds=None, deps=make_deps(fake), now=NOW) == "needs_contact"
    assert fake.drafts == [] and app.followup_count == 0


def test_followup_requires_resume_for_cold_email(db):
    app = add_app(db, contact_email="hr@canva.com", contact_source="manual")
    fake = FakeGmail()
    status = follow_up(db, user_of(db), app, creds=None, deps=make_deps(fake, resume=None), now=NOW)
    assert status == "failed" and "resume" in app.followup_note.lower()
    assert fake.drafts == []


def test_run_followups_respects_per_run_cap(db, monkeypatch):
    from app.config import get_settings

    for i in range(5):
        add_app(db, company=f"Co{i}", contact_email=f"hr@co{i}.com", contact_source="thread", thread_id=f"t{i}")
    monkeypatch.setattr(get_settings(), "followup_max_per_run", 2)
    fake = FakeGmail()
    r = run_followups(db, user_of(db), creds=None, deps=make_deps(fake), now=NOW)
    assert r.due == 5 and r.drafted == 2 and len(fake.drafts) == 2


def test_tracker_records_thread_contact_but_not_noreply(db):
    uid = user_of(db).id

    def email(sender, gid, days_ago):
        e = Email(
            user_id=uid, gmail_id=gid, thread_id=f"th-{gid}", message_id_header=f"<{gid}@x>",
            sender=sender, subject=f"Subj {gid}", category="application_confirmation",
            company="Canva", role="Grad", received_at=NOW - timedelta(days=days_ago),
        )
        db.add(e)
        db.flush()
        return e

    app = link_email_to_application(db, email("Canva <no-reply@canva.com>", "a", 5))
    assert app.contact_email is None and app.thread_id == "th-a"
    link_email_to_application(db, email("Sarah <sarah@canva.com>", "b", 2))
    assert app.contact_email == "sarah@canva.com" and app.contact_source == "thread"
    assert app.thread_id == "th-b" and app.last_message_id == "<b@x>"


# --- sources -----------------------------------------------------------------

from app.services.sources import backfill_sources, detect_source, merge_source  # noqa: E402


@pytest.mark.parametrize(
    "sender,text,expected",
    [
        ("SEEK <noreply@s.seek.com.au>", "", "seek"),
        ("LinkedIn <jobs-noreply@linkedin.com>", "", "linkedin"),
        ("Indeed Apply <indeedapply@indeed.com>", "", "indeed"),
        ("GradConnection <hello@gradconnection.com>", "", "gradconnection"),
        ("Workday <canva@myworkday.com>", "Thanks for applying via SEEK", "seek"),
        ("Talent <talent@canva.com>", "We received your application", "company"),
        ("Jane <jane.recruiter@gmail.com>", "", "other"),
        ("Atlassian <no-reply@atlassian.com>", "We seek passionate people", "company"),
    ],
)
def test_detect_source(sender, text, expected):
    assert detect_source(sender, text) == expected


def test_merge_source_keeps_board_over_company():
    assert merge_source(None, "company") == "company"
    assert merge_source("seek", "company") == "seek"
    assert merge_source("company", "linkedin") == "linkedin"
    assert merge_source("other", "company") == "company"


def test_seek_followups_off_by_default_and_toggleable(db):
    user = user_of(db)
    add_app(db, company="SeekCo", source="seek")
    add_app(db, company="DirectCo", source="company")
    assert [a.company for a in due_applications(db, user, now=NOW)] == ["DirectCo"]
    user.followup_off_sources = ""  # user turned Seek back on
    assert {a.company for a in due_applications(db, user, now=NOW)} == {"SeekCo", "DirectCo"}
    user.followup_off_sources = "company,seek"
    assert due_applications(db, user, now=NOW) == []


def test_backfill_sources_from_linked_emails(db):
    app = add_app(db, company="Canva")
    db.add(Email(user_id=app.user_id, application_id=app.id, gmail_id="x", thread_id="t",
                 sender="SEEK <noreply@seek.com.au>", subject="Application sent", category="application_confirmation"))
    lonely = add_app(db, company="Manual Co", role="Dev")
    db.commit()
    assert backfill_sources(db) == 2
    assert app.source == "seek" and lonely.source == "other"


# --- followed up column ------------------------------------------------------

from app.services.followups import reconcile_drafts  # noqa: E402


def test_auto_send_moves_card_to_followed_up(db):
    user = user_of(db)
    user.followup_auto_send = True
    app = add_app(db, contact_email="sarah@canva.com", contact_source="thread", thread_id="t1")
    follow_up(db, user, app, creds=None, deps=make_deps(FakeGmail()), now=NOW)
    assert app.status == "followed_up" and app.followup_status == "sent"


def test_draft_stays_in_applied_until_sent(db):
    app = add_app(db, contact_email="sarah@canva.com", contact_source="thread", thread_id="t1")
    follow_up(db, user_of(db), app, creds=None, deps=make_deps(FakeGmail()), now=NOW)
    assert app.status == "applied" and app.followup_status == "drafted"


from app.services.gmail import SentMessage  # noqa: E402


def sent(thread, to, at):
    return SentMessage("m", thread, {to} if to else set(), at)


def test_reconcile_detects_sent_and_deleted_drafts(db):
    user = user_of(db)
    sent_app = add_app(db, company="Sent Co", followup_status="drafted", followup_draft_id="d1",
                       followup_to="hr@sent.co", followed_up_at=NOW, followup_count=1)
    gone_app = add_app(db, company="Gone Co", followup_status="drafted", followup_draft_id="d2",
                       followup_to="hr@gone.co", followed_up_at=NOW, followup_count=1)
    still_app = add_app(db, company="Still Co", followup_status="drafted", followup_draft_id="d3",
                        followup_to="hr@still.co", followed_up_at=NOW, followup_count=1)
    deps = FollowupDeps(
        draft_exists=lambda creds, d: d == "d3",
        list_sent_since=lambda creds, since: [sent("x", "hr@sent.co", NOW + timedelta(minutes=10))],
    )
    assert reconcile_drafts(db, user, creds=None, deps=deps, now=NOW + timedelta(hours=1)) == 1
    assert sent_app.status == "followed_up" and sent_app.followup_status == "sent"
    assert gone_app.status == "applied" and gone_app.followup_status == "discarded"
    assert still_app.followup_status == "drafted"


def test_reconcile_detects_handwritten_reply_in_thread(db):
    app = add_app(db, company="Thread Co", thread_id="t-9")
    deps = FollowupDeps(list_sent_since=lambda creds, since: [sent("t-9", "someone@thread.co", NOW)])
    assert reconcile_drafts(db, user_of(db), creds=None, deps=deps, now=NOW) == 1
    assert app.status == "followed_up"


def test_reconcile_ignores_original_application_email(db):
    # Applied by emailing hr@ the same day: that's the application, not a follow-up.
    applied_at = NOW - timedelta(days=4)
    app = add_app(db, company="Mail Co", contact_email="hr@mail.co", contact_source="manual", last_activity=applied_at)
    same_day = FollowupDeps(list_sent_since=lambda c, s: [sent("a", "hr@mail.co", applied_at + timedelta(hours=3))])
    assert reconcile_drafts(db, user_of(db), creds=None, deps=same_day, now=NOW) == 0
    later = FollowupDeps(list_sent_since=lambda c, s: [sent("b", "hr@mail.co", applied_at + timedelta(days=3))])
    assert reconcile_drafts(db, user_of(db), creds=None, deps=later, now=NOW) == 1
    assert app.status == "followed_up"


def test_reconcile_ignores_mail_before_last_company_message(db):
    app = add_app(db, company="Old Co", thread_id="t-1", last_activity=NOW)
    deps = FollowupDeps(list_sent_since=lambda c, s: [sent("t-1", None, NOW - timedelta(hours=1))])
    assert reconcile_drafts(db, user_of(db), creds=None, deps=deps, now=NOW) == 0
    assert app.status == "applied"


def test_reply_after_follow_up_moves_card_forward(db):
    uid = user_of(db).id
    app = add_app(db, company="Canva", role="Grad", status="followed_up")
    e = Email(user_id=uid, gmail_id="i1", thread_id="t", sender="sarah@canva.com", subject="Interview",
              category="interview", company="Canva", role="Grad", received_at=NOW)
    db.add(e)
    db.flush()
    link_email_to_application(db, e)
    assert app.status == "interview"
    e2 = Email(user_id=uid, gmail_id="c1", thread_id="t", sender="no-reply@canva.com", subject="Received",
               category="application_confirmation", company="Canva", role="Grad", received_at=NOW)
    db.add(e2)
    db.flush()
    link_email_to_application(db, e2)
    assert app.status == "interview"  # never moves backwards
