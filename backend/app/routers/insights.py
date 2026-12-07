from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user
from app.models import User
from app.services.insights import compute

router = APIRouter(tags=["insights"])


@router.get("/insights")
def insights(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return compute(db, user)
