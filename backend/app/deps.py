from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in")
    return user


def real_user(user: User = Depends(current_user)) -> User:
    """For actions that need a real Gmail account (sync, drafts, follow-ups, uploads)."""
    if user.is_demo:
        raise HTTPException(status_code=403, detail="demo")
    return user


def token_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Browser-extension auth: a personal access token in the Authorization header.
    Deliberately ignores the session cookie, so these routes can't be driven by
    another website (no CSRF) and the extension never touches the web login."""
    from app.services import tokens

    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    user = tokens.user_for(db, token.strip()) if scheme.lower() == "bearer" else None
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or revoked token. Create a new one in JobPilot Settings.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user
