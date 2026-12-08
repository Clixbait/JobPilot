"""Free checks that run before an email is sent to the AI.

Most of an inbox (receipts, login codes, newsletters, social notifications) has
nothing to do with job hunting. These rules skip those emails without spending
tokens, and trim what does go to the AI down to the part that matters.

The rules are tuned to let through anything that might be job-related:
missing a recruiter email costs far more than a few cents of tokens.
"""

import re
from dataclasses import dataclass

from app.services.contacts import ATS_DOMAINS, address_of

# Job boards also send lots of non-job mail (connection requests, newsletters).
BOARD_DOMAINS = ("seek.com.au", "seek.com", "linkedin.com", "indeed.com", "indeedemail.com",
                 "gradconnection.com", "prosple.com", "gradaustralia.com.au", "glassdoor.com")
# Applicant-tracking systems and assessment platforms: always job-related.
ALWAYS_JOB_DOMAINS = tuple(
    d for d in ATS_DOMAINS if not any(d == b or d.endswith("." + b) or b.endswith(d) for b in BOARD_DOMAINS)
) + (
    "hackerrank.com", "codility.com", "codesignal.com", "testgorilla.com", "hirevue.com",
    "pymetrics.ai", "shl.com", "talegent.com", "vervoe.com", "sapling.ai", "applied.com",
    "cappfinity.com", "criteriacorp.com", "revelian.com", "jobadder.com", "livehire.com",
)
_JOB_WORDS = re.compile(
    r"\b(applications?|applying|applied|apply|interviews?|assessments?|offers?|candidates?|candidacy|"
    r"positions?|roles?|vacanc(?:y|ies)|recruit\w*|hiring|hire|intern(?:ship)?s?|graduate|grad program|"
    r"shortlist\w*|unsuccessful|successful|next steps?|talent|careers?|resume|cv|cover letter|"
    r"onboarding|employment|job|jobs|coding (?:test|challenge)|online test|video interview|"
    r"phone screen|screening call|availability|start date)\b",
    re.IGNORECASE,
)
_NOISE_SUBJECT = re.compile(
    r"\b(receipt|your order|order (?:confirmed|#|number)|invoice|tax invoice|payment (?:received|confirmation)|"
    r"verification code|security code|one[- ]time (?:code|password)|\botp\b|sign[- ]in|log[- ]?in attempt|"
    r"password reset|reset your password|security alert|new device|delivered|out for delivery|shipped|"
    r"tracking number|statement is ready|subscription|renewal|newsletter|webinar|% off|sale ends|"
    r"limited time|unsubscribe|your trip|ride with|rate your|review your)\b",
    re.IGNORECASE,
)
# Strong job phrases that override a noisy-looking subject.
_STRONG = re.compile(
    r"\b(interview|assessment|offer of employment|job offer|your application|thank you for applying|"
    r"application (?:received|update|status)|unsuccessful|shortlisted|next steps)\b",
    re.IGNORECASE,
)


def _domain(sender: str) -> str:
    return address_of(sender).partition("@")[2]


def _matches(domain: str, options: tuple[str, ...]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in options)


@dataclass
class Decision:
    send_to_ai: bool
    reason: str


def decide(
    sender: str,
    subject: str,
    body: str,
    *,
    thread_id: str | None = None,
    known_threads: set[str] | frozenset[str] = frozenset(),
    known_domains: set[str] | frozenset[str] = frozenset(),
) -> Decision:
    domain = _domain(sender)
    subject = subject or ""

    if thread_id and thread_id in known_threads:
        return Decision(True, "reply in a tracked application thread")
    if domain and _matches(domain, ALWAYS_JOB_DOMAINS):
        return Decision(True, "applicant-tracking or assessment platform")
    if domain and domain in known_domains:
        return Decision(True, "from a company you've applied to")

    subject_hits = len(_JOB_WORDS.findall(subject))
    body_hits = len(_JOB_WORDS.findall(body[:3000]))
    strong = bool(_STRONG.search(subject) or _STRONG.search(body[:1500]))

    if _NOISE_SUBJECT.search(subject) and not _STRONG.search(subject):
        return Decision(False, "looks like a receipt, code, notification or promo")
    if domain and _matches(domain, BOARD_DOMAINS):
        # Job boards: only actual application/job emails, not social notifications.
        if strong or subject_hits:
            return Decision(True, "job board email about a job or application")
        return Decision(False, "job board notification")
    if strong or subject_hits >= 1 or body_hits >= 3:
        return Decision(True, "mentions jobs or applications")
    return Decision(False, "no job-related signals")


# --- trimming ------------------------------------------------------------------

_QUOTE_START = re.compile(
    r"^(?:On .{4,200}wrote:|-{2,}\s*Original Message\s*-{2,}|From: .+\n(?:Sent|Date): |"
    r"_{10,}|Sent from my (?:iPhone|Android|mobile))",
    re.IGNORECASE | re.MULTILINE,
)
_FOOTER = re.compile(
    r"^(?:This (?:e-?mail|message) (?:and any attachments )?(?:is|may be) confidential|"
    r"CONFIDENTIALITY NOTICE|To unsubscribe|You (?:are )?receiv(?:ed|ing) this (?:e-?mail|message) because|"
    r"Unsubscribe|Privacy Policy \|)",
    re.IGNORECASE | re.MULTILINE,
)
TRIMMED_MAX_CHARS = 3000


def trim_body(body: str) -> str:
    """Drop quoted replies, legal footers and blank-line padding to save tokens."""
    text = body or ""
    for pattern in (_QUOTE_START, _FOOTER):
        m = pattern.search(text)
        if m and m.start() > 40:  # keep it if that's all there is
            text = text[: m.start()]
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:TRIMMED_MAX_CHARS]
