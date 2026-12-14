"""Deleting an account and everything stored for it."""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models import ApiToken, Application, Email, Event, LLMUsage, Resume, User


def delete_user_data(db: Session, user: User) -> None:
    # Explicit deletes: SQLite doesn't enforce ON DELETE CASCADE by default.
    for model in (ApiToken, Event, LLMUsage, Resume, Email, Application):
        db.execute(delete(model).where(model.user_id == user.id))
    db.delete(user)
