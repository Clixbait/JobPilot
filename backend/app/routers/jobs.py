from fastapi import APIRouter, Depends

from app import jobs
from app.deps import current_user
from app.models import User

router = APIRouter(tags=["jobs"])

KINDS = ("sync", "followups", "rescan")


@router.get("/jobs/{kind}")
def job_status(kind: str, user: User = Depends(current_user)):
    """Status of the user's latest background job of this kind."""
    job = jobs.get(user.id, kind) if kind in KINDS else None
    if job is None:
        return {"kind": kind, "status": "idle"}
    return {
        "kind": kind,
        "status": job.status,
        "result": job.result,
        "error": job.error,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }
