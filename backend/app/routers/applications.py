from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user
from app.models import Application, User
from app.schemas import ApplicationOut, ApplicationUpdate, Stats
from app.services.tracker import STATUSES

router = APIRouter(tags=["applications"])


@router.get("/applications", response_model=list[ApplicationOut])
def list_applications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = (
        select(Application)
        .where(Application.user_id == user.id)
        .order_by(Application.last_activity.desc())
    )
    return db.scalars(q).all()


@router.patch("/applications/{app_id}", response_model=ApplicationOut)
def update_application(
    app_id: int,
    body: ApplicationUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    app = db.get(Application, app_id)
    if app is None or app.user_id != user.id:
        raise HTTPException(404, "Application not found")
    if body.status not in STATUSES:
        raise HTTPException(422, f"status must be one of {STATUSES}")
    app.status = body.status
    db.commit()
    return app


@router.get("/stats", response_model=Stats)
def stats(user: User = Depends(current_user), db: Session = Depends(get_db)):
    apps = db.scalars(select(Application).where(Application.user_id == user.id)).all()
    by_status = {s: 0 for s in STATUSES}
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1

    # Leads (recruiter outreach) aren't applications the user sent.
    sent = len(apps) - by_status["lead"]
    responded = sum(by_status[s] for s in ("assessment", "interview", "offer", "rejected"))
    interviewed = by_status["interview"] + by_status["offer"]
    return Stats(
        total_applications=len(apps),
        by_status=by_status,
        response_rate=round(responded / sent, 3) if sent else 0.0,
        interview_rate=round(interviewed / sent, 3) if sent else 0.0,
    )
