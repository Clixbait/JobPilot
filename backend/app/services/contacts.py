"""Work out who to send a follow-up to.

Order of preference:
1. A real (not no-reply) address from the company's own email to the user.
2. An address the user entered manually.
3. The company's publicly listed role-based address (careers@, hr@, ...) from
   Hunter.io Domain Search.

The LLM is never asked to come up with an email address: models invent
plausible-looking addresses, which would bounce or reach the wrong person.
"""

import re
from dataclasses import dataclass
from email.utils import parseaddr

import httpx

from app.config import get_settings

HUNTER_URL = "https://api.hunter.io/v2/domain-search"

_NOREPLY_RE = re.compile(
    r"(no[-_.]?reply|do[-_.]?not[-_.]?reply|notifications?|mailer[-_.]?daemon|bounce|automated|alerts?)",
    re.IGNORECASE,
)
# Applicant-tracking / job-board platforms send on behalf of companies; replies
# to these addresses don't reach a person at the company.
ATS_DOMAINS = (
    "myworkday.com", "myworkdayjobs.com", "workday.com", "greenhouse.io", "lever.co",
    "smartrecruiters.com", "icims.com", "taleo.net", "successfactors.com", "jobvite.com",
    "ashbyhq.com", "workable.com", "bamboohr.com", "pageuppeople.com", "seek.com.au",
    "linkedin.com", "indeed.com", "gradconnection.com", "prosple.com", "teamtailor.com",
)
# Best role-based mailboxes for a job follow-up, most relevant first.
PREFERRED_PREFIXES = (
    "careers", "career", "recruitment", "recruiting", "recruiter", "talent", "jobs",
    "hiring", "graduates", "graduate", "earlycareers", "people", "hr", "humanresources",
)
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def address_of(sender: str) -> str:
    return parseaddr(sender or "")[1].lower()


def is_valid_email(address: str | None) -> bool:
    return bool(address and _EMAIL_RE.match(address))


def is_usable_reply_address(sender: str) -> bool:
    """True if replying to this sender would plausibly reach a person at the company."""
    addr = address_of(sender)
    if not is_valid_email(addr):
        return False
    local, _, domain = addr.partition("@")
    if _NOREPLY_RE.search(local):
        return False
    return not any(domain == d or domain.endswith("." + d) for d in ATS_DOMAINS)


@dataclass
class LookupResult:
    email: str
    domain: str
    confidence: int


def pick_best_generic(emails: list[dict]) -> dict | None:
    """Choose the best role-based address from a Hunter Domain Search result."""
    generic = [
        e for e in emails
        if e.get("type") == "generic"
        and is_valid_email(e.get("value"))
        and not _NOREPLY_RE.search(e["value"].split("@")[0])
    ]
    if not generic:
        return None

    def score(e: dict) -> tuple[int, int]:
        local = e["value"].split("@")[0].lower().replace(".", "").replace("-", "")
        rank = next((i for i, p in enumerate(PREFERRED_PREFIXES) if local.startswith(p)), None)
        # Preferred mailboxes first; otherwise fall back to e.g. info@/contact@.
        return (0 if rank is not None else 1, rank or 0) + (-(e.get("confidence") or 0),)  # type: ignore[return-value]

    return sorted(generic, key=score)[0]


def lookup_company_email(company: str, *, client: httpx.Client | None = None) -> LookupResult | None:
    settings = get_settings()
    if not settings.hunter_api_key or not company:
        return None
    params = {"company": company, "type": "generic", "limit": 10, "api_key": settings.hunter_api_key}
    owns_client = client is None
    client = client or httpx.Client(timeout=15)
    try:
        resp = client.get(HUNTER_URL, params=params)
        if resp.status_code != 200:
            return None
        data = resp.json().get("data") or {}
    except (httpx.HTTPError, ValueError):
        return None
    finally:
        if owns_client:
            client.close()

    best = pick_best_generic(data.get("emails") or [])
    if not best:
        return None
    return LookupResult(
        email=best["value"].lower(), domain=data.get("domain") or "", confidence=best.get("confidence") or 0
    )
