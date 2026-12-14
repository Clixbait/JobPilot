"""Personal access tokens for the browser extension.

Tokens look like `jp_<43 random chars>` (256 bits). Only their SHA-256 is stored, so
a database leak doesn't reveal usable tokens; a plain hash (rather than bcrypt) is
fine because the token is long and random, not a guessable password.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ApiToken, User

PREFIX = "jp_"
MAX_TOKENS_PER_USER = 5


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create(db: Session, user: User, name: str) -> tuple[ApiToken, str]:
    count = db.scalar(select(func.count()).select_from(ApiToken).where(ApiToken.user_id == user.id))
    if count >= MAX_TOKENS_PER_USER:
        raise ValueError(f"You can have up to {MAX_TOKENS_PER_USER} tokens. Revoke one first.")
    token = PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(user_id=user.id, name=name.strip()[:100] or "Browser extension",
                   token_hash=_hash(token), prefix=token[:10])
    db.add(row)
    db.commit()
    return row, token


def user_for(db: Session, token: str) -> User | None:
    if not token.startswith(PREFIX) or len(token) > 100:
        return None
    row = db.scalar(select(ApiToken).where(ApiToken.token_hash == _hash(token)))
    if not row:
        return None
    now = datetime.now(timezone.utc)
    if not row.last_used_at or now - row.last_used_at > timedelta(minutes=5):  # don't write on every call
        row.last_used_at = now
        db.commit()
    return db.get(User, row.user_id)
