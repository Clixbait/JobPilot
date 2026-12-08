from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.models import LLMUsage, User
from app.services import usage
from app.services.prefilter import decide, trim_body


@pytest.mark.parametrize(
    "sender,subject,body,expected",
    [
        # job emails go to the AI
        ("Talent <talent@canva.com>", "Your application for Graduate Engineer", "", True),
        ("Sarah <sarah@smallco.com.au>", "Quick chat?", "Hi Chris, we'd love to set up an interview next week for the role.", True),
        ("Workday <canva@myworkday.com>", "Action required", "", True),
        ("HackerRank <support@hackerrank.com>", "Reminder", "", True),
        ("LinkedIn <jobs-noreply@linkedin.com>", "Your application was sent to Atlassian", "", True),
        ("SEEK <noreply@seek.com.au>", "Thank you for applying", "", True),
        ("Recruiter <amy@gmail.com>", "Opportunity", "Hiring for a junior role, interested in the position? Send your resume", True),
        ("HR <hr@co.com>", "Receipt of your application", "Thank you for applying", True),  # strong beats noisy word
        # noise gets skipped
        ("Uber Receipts <noreply@uber.com>", "Your Thursday evening trip with Uber", "Total $23.50", False),
        ("Google <no-reply@accounts.google.com>", "Security alert", "New sign-in on Windows", False),
        ("CommBank <alerts@cba.com.au>", "Your statement is ready", "", False),
        ("LinkedIn <messages-noreply@linkedin.com>", "Sam wants to connect", "Accept the invite", False),
        ("JB Hi-Fi <news@jbhifi.com.au>", "20% off this weekend only", "Sale ends Sunday", False),
        ("Mum <mum@gmail.com>", "Dinner Sunday?", "Are you coming for dinner", False),
    ],
)
def test_decide(sender, subject, body, expected):
    assert decide(sender, subject, body).send_to_ai is expected


def test_known_thread_and_company_domain_always_go_through():
    assert decide("Sam <sam@acme.io>", "Re: quick question", "thanks!", thread_id="t1", known_threads={"t1"}).send_to_ai
    assert decide("Sam <sam@acme.io>", "Hello", "thanks!", known_domains={"acme.io"}).send_to_ai
    assert not decide("Sam <sam@acme.io>", "Hello", "thanks!").send_to_ai


def test_trim_body_drops_quotes_and_footers():
    body = (
        "Hi Chris,\n\nWe'd like to invite you to an interview on Tuesday.\n\n\n\nThanks,\nAmy\n\n"
        "On Mon, 7 Dec 2026 at 10:00, Chris <c@x.com> wrote:\n> Hi Amy, following up on my application\n> ...\n"
    )
    out = trim_body(body)
    assert "invite you to an interview" in out and "wrote:" not in out and ">" not in out
    assert "\n\n\n" not in out
    footer = "Hello, your assessment link is below and expires Friday.\n\nThis email is confidential and intended only for the recipient" + " blah" * 400
    assert "confidential" not in trim_body(footer)
    assert len(trim_body("x" * 10000)) == 3000


def test_usage_is_saved_on_next_commit_with_user(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path/'u.db'}")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    u = User(email="c@x.com")
    db.add(u)
    db.commit()
    with usage.for_user(u.id):
        usage.record(purpose="classify", model="m", input_tokens=1200, output_tokens=80)
        usage.record(purpose="classify", model="m", input_tokens=800, output_tokens=40)
    usage.record(purpose="followup", model="m", input_tokens=500, output_tokens=200)  # no user context
    db.commit()
    rows = db.query(LLMUsage).all()
    assert len(rows) == 3 and sum(r.user_id == u.id for r in rows) == 2
    s = usage.month_summary(db, u.id, timezone.utc)
    assert s["calls"] == 2 and s["input_tokens"] == 2000 and s["by_purpose"]["classify"]["output_tokens"] == 120


def test_llm_complete_records_usage(monkeypatch):
    from types import SimpleNamespace

    from app.config import get_settings
    from app.services import llm

    settings = get_settings()
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    fake_resp = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))],
        usage=SimpleNamespace(prompt_tokens=321, completion_tokens=12),
    )

    class FakeClient:
        def __init__(self, **kw):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: fake_resp))

    import openai

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    seen = []
    monkeypatch.setattr(usage, "record", lambda **kw: seen.append(kw))
    assert llm.complete("s", "u", purpose="classify") == "{}"
    assert seen == [{"purpose": "classify", "model": settings.openai_model, "input_tokens": 321, "output_tokens": 12}]
