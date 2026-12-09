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
