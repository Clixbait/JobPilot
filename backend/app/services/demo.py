"""'Try the demo': a throwaway account filled with realistic sample data.

Every visitor gets their own copy (so they can drag cards around without
affecting anyone else). Demo accounts have no Google tokens, so the scheduler
never touches them, and routes that need Gmail, the AI or Hunter refuse them
(see app.deps.real_user). They're deleted after DEMO_TTL_HOURS.

All companies are made up; addresses use the reserved .example domain.
"""

import re
import secrets
from datetime import datetime, time, timedelta, timezone
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Application, Email, Event, LLMUsage, Resume, User
from app.services.accounts import delete_user_data
from app.services.events import local_tz

DEMO_NAME = "Alex Chen"
ABOUT_ME = (
    "Final-year computer science student in Sydney looking for a graduate software role. "
    "I've built a full-stack job search app (FastAPI + Next.js), interned as a support developer, "
    "and I enjoy backend work, automation and security."
)

BOARD_SENDERS = {
    "seek": "SEEK <noreply@seek.example>",
    "linkedin": "LinkedIn <jobs-noreply@linkedin.example>",
    "indeed": "Indeed <no-reply@indeed.example>",
    "gradconnection": "GradConnection <noreply@gradconnection.example>",
    "prosple": "Prosple <noreply@prosple.example>",
}

# company, role, source, applied (days ago), replies [(category, days after applying)],
# follow-up sent (days after applying) or None
APPS: list[tuple[str, str, str, int, list[tuple[str, int]], int | None]] = [
    ("Bluegum Software", "Graduate Software Engineer", "company", 62, [("assessment", 6), ("interview", 15), ("offer", 30)], None),
    ("Harbourline Bank", "Technology Graduate Program", "gradconnection", 40, [("assessment", 8), ("interview", 20)], None),
    ("Koala Analytics", "Junior Data Engineer", "linkedin", 21, [("interview", 9)], 4),
    ("Northwind Telco", "Graduate Cyber Security Analyst", "prosple", 12, [("assessment", 6)], 4),
    ("Saltwater Games", "Junior Backend Developer", "company", 9, [("assessment", 4)], None),
    ("Redgum Health", "Software Engineering Intern", "indeed", 50, [("rejection", 12)], None),
    ("Paperbark Labs", "Graduate Developer", "seek", 45, [("rejection", 20)], None),
    ("Coastline Insurance", "IT Graduate", "gradconnection", 38, [("assessment", 7), ("rejection", 18)], None),
    ("Wattle Logistics", "Junior Software Engineer", "linkedin", 30, [("rejection", 9)], 4),
    ("Ironbark Energy", "Graduate Data Analyst", "prosple", 26, [("rejection", 14)], None),
    ("Lyrebird AI", "Machine Learning Intern", "company", 18, [("rejection", 6)], 4),
    ("Kookaburra Media", "Junior Full Stack Developer", "linkedin", 11, [], 4),
    ("Cockatoo Cloud", "Graduate Cloud Engineer", "company", 9, [], 3),
    ("Bilby Finance", "Technology Intern", "indeed", 14, [], 5),
    ("Quokka Retail", "Graduate Software Developer", "gradconnection", 17, [], 4),
    ("Platypus Systems", "Junior DevOps Engineer", "company", 5, [], None),
    ("Echidna Security", "Graduate Security Engineer", "linkedin", 4, [], None),
    ("Magpie Studios", "Junior Frontend Developer", "company", 3, [], None),
    ("Dingo Freight", "Graduate Software Engineer", "seek", 6, [], None),
    ("Banksia Group", "IT Support Graduate", "seek", 8, [], None),
    ("Jacaranda Tech", "Software Engineering Intern", "indeed", 2, [], None),
    ("Waratah Consulting", "Graduate Technology Consultant", "gradconnection", 1, [], None),
    ("Tasman Robotics", "Junior Software Engineer", "company", 4, [], None),
    ("Emu Payments", "Graduate Engineer", "seek", 34, [], None),
    ("Galah Software", "Junior Developer", "seek", 27, [], None),
    ("Cassowary Corp", "Junior Software Engineer", "seek", 40, [], None),
    ("Wombat Works", "Graduate Developer", "indeed", 19, [], None),
]
LEADS = [
    ("Brightwave Recruitment", "Software Engineer (contract)", "linkedin", 3),
    ("Summit Talent", "Graduate Developer", "other", 7),
]
DRAFTED = "Tasman Robotics"  # has a follow-up draft waiting in Gmail

STATUS_FOR = {"assessment": "assessment", "interview": "interview", "offer": "offer", "rejection": "rejected"}

REPLY_TEXT = {
    "assessment": (
        "Next step: online assessment for {role}",
        "Thanks for applying. We'd like to invite you to complete a short online coding assessment.",
        "Invites Alex to an online coding assessment.",
    ),
    "interview": (
        "Interview invitation: {role}",
        "We enjoyed your assessment and would love to chat. Please pick a time for a video interview.",
        "Invites Alex to an interview; asks to book a time.",
    ),
    "offer": (
        "Your offer from {company}",
        "We're delighted to offer you the {role} position. Your contract is attached.",
        "Job offer with contract attached; asks for a reply.",
    ),
    "rejection": (
        "Update on your application",
        "Thank you for your interest. Unfortunately we won't be progressing your application.",
        "Application unsuccessful.",
    ),
}


def _slug(company: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", company.lower())


def _at(now: datetime, days_ago: float, hour: int = 10, minute: int = 0) -> datetime:
    """A local-time moment `days_ago` days before now, returned in UTC."""
    tz = local_tz()
    day = (now.astimezone(tz) - timedelta(days=days_ago)).date()
    return datetime.combine(day, time(hour, minute), tzinfo=tz).astimezone(timezone.utc)


@lru_cache(maxsize=1)
def _resume_pdf() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, DEMO_NAME, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", size=11)
    pdf.multi_cell(0, 6, "Sample resume for the JobPilot demo.\n\n" + ABOUT_ME)
    return bytes(pdf.output())


def create_demo_user(db: Session, *, now: datetime | None = None) -> User:
    now = now or datetime.now(timezone.utc)
    user = User(
        email=f"demo-{secrets.token_hex(6)}@demo.jobpilot.example",
        name=DEMO_NAME,
        is_demo=True,
        about_me=ABOUT_ME,
        followup_days=3,
        resume_filename="Alex_Chen_Resume.pdf",
        created_at=now,
    )
    db.add(user)
    db.flush()
    db.add(Resume(user_id=user.id, filename=user.resume_filename, data=_resume_pdf(), uploaded_at=now))

    n = 0
    emails_by_company: dict[str, dict[str, Email]] = {}

    def add_email(app: Application | None, company: str, role: str, category: str, when: datetime,
                  sender: str, subject: str, snippet: str, summary: str) -> Email:
        nonlocal n
        n += 1
        e = Email(
            user_id=user.id, application=app, gmail_id=f"demo-{n}", thread_id=f"demo-t-{_slug(company)}",
            sender=sender, subject=subject, snippet=snippet, received_at=when, category=category,
            company=company, role=role, confidence=0.95, summary=summary, created_at=when,
        )
        db.add(e)
        db.add(LLMUsage(user_id=user.id, created_at=when, purpose="classify", model="gpt-4.1-mini",
                        input_tokens=620 + (n * 37) % 300, output_tokens=70 + (n * 13) % 40))
        emails_by_company.setdefault(company, {})[category] = e
        return e

    for company, role, source, applied_ago, replies, fu_after in APPS:
        slug = _slug(company)
        applied = _at(now, applied_ago, 9 + applied_ago % 8, (applied_ago * 7) % 60)
        app = Application(
            user_id=user.id, company=company, role=role, source=source, status="applied",
            created_at=applied, last_activity=applied, followup_status="none", followup_count=0,
            thread_id=f"demo-t-{slug}", last_subject=f"Your application for {role}",
        )
        db.add(app)
        sender = BOARD_SENDERS.get(source, f"{company} Careers <no-reply@careers.{slug}.example>")
        add_email(app, company, role, "application_confirmation", applied, sender,
                  f"Your application for {role}", f"Thanks for applying to {company}. We've received your application.",
                  f"Confirms Alex's application for {role}.")

        if fu_after is not None:
            sent = _at(now, applied_ago - fu_after, 9, 30)
            app.followup_status, app.followup_count, app.followed_up_at = "sent", 1, sent
            app.followup_to = f"careers@{slug}.example"
            app.followup_text = (
                f"Hi {company} team,\n\nI applied for the {role} role on {applied.astimezone(local_tz()):%d %B} "
                "and wanted to check in. I'm still very interested and happy to share anything else that helps.\n\n"
                f"Thanks,\n{DEMO_NAME}"
            )
            app.status, app.last_activity = "followed_up", sent

        for category, after in replies:
            when = _at(now, applied_ago - after, 11 + after % 5, (after * 11) % 60)
            subject, snippet, summary = REPLY_TEXT[category]
            add_email(app, company, role, category, when, f"{company} Talent <talent@{slug}.example>",
                      subject.format(role=role, company=company), snippet.format(role=role), summary)
            app.status, app.last_activity = STATUS_FOR[category], when
            app.contact_email, app.contact_source = f"talent@{slug}.example", "thread"
            app.last_subject = subject.format(role=role, company=company)

        if company == DRAFTED:
            app.followup_status, app.followed_up_at = "drafted", now - timedelta(hours=2)
            app.followup_to = f"careers@{slug}.example"
            app.followup_note = "Careers inbox found with Hunter.io; resume and cover letter attached"
            app.followup_text = f"Hi {company} team,\n\nI recently applied for the {role} role...\n\nThanks,\n{DEMO_NAME}"

    for company, role, source, ago in LEADS:
        when = _at(now, ago, 14)
        app = Application(user_id=user.id, company=company, role=role, source=source, status="lead",
                          created_at=when, last_activity=when, followup_status="none", followup_count=0)
        db.add(app)
        add_email(app, company, role, "recruiter_outreach", when, f"Jordan at {company} <jordan@{_slug(company)}.example>",
                  f"{role} opportunity", "Came across your profile and thought you'd be a great fit for a role I'm hiring for.",
                  "Recruiter reaching out about a role.")

    db.flush()
    apps = {a.company: a for a in db.scalars(select(Application).where(Application.user_id == user.id))}

    def event(company: str, kind: str, title: str, starts: datetime, *, hours: float | None = None,
              all_day: bool = False, from_email: str | None = None, source: str = "email") -> None:
        db.add(Event(
            user_id=user.id, application_id=apps[company].id, kind=kind, title=title, starts_at=starts,
            ends_at=starts + timedelta(hours=hours) if hours else None, all_day=all_day, source=source,
            email_id=emails_by_company[company][from_email].id if from_email else None,
        ))

    event("Harbourline Bank", "interview", "Final interview", _at(now, -2, 10), hours=1, from_email="interview")
    event("Koala Analytics", "interview", "Technical interview", _at(now, -5, 14), hours=1.5, from_email="interview")
    event("Northwind Telco", "assessment", "Online assessment due", _at(now, -3, 23, 59), from_email="assessment")
    event("Saltwater Games", "deadline", "Take-home challenge due", _at(now, -6, 0), all_day=True, from_email="assessment")
    event("Bluegum Software", "deadline", "Reply to offer", _at(now, -9, 0), all_day=True, source="manual")

    db.commit()
    return user


def cleanup(db: Session, *, now: datetime | None = None) -> int:
    """Delete demo accounts older than the TTL, and the oldest beyond the cap."""
    s = get_settings()
    now = now or datetime.now(timezone.utc)
    expired = list(db.scalars(select(User).where(
        User.is_demo.is_(True), User.created_at < now - timedelta(hours=s.demo_ttl_hours))))
    live = db.scalar(select(func.count()).select_from(User).where(User.is_demo.is_(True))) - len(expired)
    over = max(0, live - s.demo_max_accounts + 1)  # +1 leaves room for the one about to be made
    if over:
        expired_ids = {u.id for u in expired}
        expired += [u for u in db.scalars(
            select(User).where(User.is_demo.is_(True)).order_by(User.created_at).limit(over + len(expired_ids))
        ) if u.id not in expired_ids][:over]
    for user in expired:
        delete_user_data(db, user)
    db.commit()
    return len(expired)
