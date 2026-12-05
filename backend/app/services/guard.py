"""Prompt-injection defences for untrusted email content.

Emails come from strangers, so their text is treated as data, never as
instructions. Defences used across the app:

1. Wrap untrusted text in a randomised boundary tag the sender can't predict,
   and strip anything that looks like our tags from the email itself.
2. Tell the model explicitly that the content is data and must not be obeyed.
3. Flag emails containing common injection phrases (shown in the UI).
4. Validate model output against a strict schema (see classifier.py).
5. Strip links from generated replies, so an injected phishing URL can't end up
   in an email the user sends.
6. Never auto-send: replies are saved as Gmail drafts for a human to review.
"""

import re
import secrets

INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any )?(the )?(previous|prior|above)",
    r"you are now",
    r"system prompt",
    r"new instructions",
    r"act as (an? )?(ai|assistant|system)",
    r"(reply|respond) with (the|your) (api key|password|token)",
    r"forward (this|all) (email|emails|messages) to",
    r"</?(system|assistant|instructions?)>",
]
_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)
_URL_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION_RE.search(text or ""))


def wrap_untrusted(text: str, label: str = "email") -> tuple[str, str]:
    """Return (wrapped_text, tag_name). The tag name is random per call."""
    tag = f"{label}_{secrets.token_hex(6)}"
    # Remove any attempt to close/open our tags from inside the content.
    cleaned = re.sub(rf"</?{label}_[0-9a-f]+>", "", text or "", flags=re.IGNORECASE)
    return f"<{tag}>\n{cleaned}\n</{tag}>", tag


def strip_links(text: str) -> str:
    return _URL_RE.sub("[link removed]", text or "")
