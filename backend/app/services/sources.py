"""Work out where an application came from (Seek, LinkedIn, Indeed, ...).

Job boards send confirmations from their own domains, and the employer often
can't be contacted directly, so follow-ups can be switched off per source.
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Application, Email
from app.services.contacts import address_of

# Ordered: label shown in the UI for each source key.
SOURCES: dict[str, str] = {
    "seek": "Seek",
    "linkedin": "LinkedIn",
    "indeed": "Indeed",
    "gradconnection": "GradConnection",
    "prosple": "Prosple",
    "company": "Company site",
    "other": "Other",
}
BOARD_SOURCES = ("seek", "linkedin", "indeed", "gradconnection", "prosple")
DEFAULT_FOLLOWUP_OFF = ("seek",)

_BOARD_DOMAINS = {
    "seek": ("seek.com.au", "seek.com", "seek.co.nz"),
    "linkedin": ("linkedin.com",),
    "indeed": ("indeed.com", "indeedemail.com", "indeed.com.au"),
    "gradconnection": ("gradconnection.com",),
    "prosple": ("prosple.com", "gradaustralia.com.au"),
}
_FREEMAIL = ("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "live.com")
# e.g. "Thanks for applying via SEEK" in an email sent by the employer's own system
_MENTION_RE = re.compile(
    r"\b(?:via|through|on|from)\s+(seek|linkedin|indeed|gradconnection|prosple)\b", re.IGNORECASE
)
# Higher wins: a board beats "company" (later emails from the employer shouldn't
# hide that the application went in through Seek), and "company" beats "other".
_PRIORITY = {"other": 0, "company": 1, **{s: 2 for s in BOARD_SOURCES}}


def _domain_matches(domain: str, options: tuple[str, ...]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in options)


def detect_source(sender: str, text: str = "") -> str:
    domain = address_of(sender).partition("@")[2]
    for source, domains in _BOARD_DOMAINS.items():
        if domain and _domain_matches(domain, domains):
            return source
    mention = _MENTION_RE.search(text or "")
    if mention:
        return mention.group(1).lower()
    if not domain or _domain_matches(domain, _FREEMAIL):
        return "other"
    return "company"


def merge_source(current: str | None, new: str) -> str:
    if current is None or current not in _PRIORITY:
        return new
    return new if _PRIORITY[new] > _PRIORITY[current] else current


def backfill_sources(db: Session) -> int:
    """Fill in `source` for applications created before sources existed."""
    apps = db.scalars(select(Application).where(Application.source.is_(None))).all()
    for app in apps:
        source = None
        for email in db.scalars(select(Email).where(Email.application_id == app.id)):
            source = merge_source(source, detect_source(email.sender, f"{email.subject}\n{email.snippet}"))
        app.source = source or "other"
    db.commit()
    return len(apps)
