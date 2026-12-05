from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user
from app.models import User
from app.schemas import UserOut, UserUpdate
from app.security import get_cipher
from app.services.gmail import SCOPES, get_profile_email

router = APIRouter(prefix="/auth", tags=["auth"])


def _flow(state: str | None = None) -> Flow:
    settings = get_settings()
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(500, "Google OAuth is not configured (GOOGLE_CLIENT_ID/SECRET)")
    client_config = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.google_redirect_uri],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES, state=state)
    flow.redirect_uri = settings.google_redirect_uri
    return flow


@router.get("/google/login")
def google_login(request: Request):
    flow = _flow()
    flow.autogenerate_code_verifier = True  # PKCE
    auth_url, state = flow.authorization_url(
        access_type="offline", prompt="consent", include_granted_scopes="false"
    )
    # Stored in the signed session cookie; checked on callback to stop CSRF.
    request.session["oauth_state"] = state
    request.session["code_verifier"] = flow.code_verifier
    return RedirectResponse(auth_url)


@router.get("/google/callback")
def google_callback(request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    state = request.session.pop("oauth_state", None)
    verifier = request.session.pop("code_verifier", None)
    if not state or request.query_params.get("state") != state:
        raise HTTPException(400, "Invalid OAuth state")
    if "error" in request.query_params:
        return RedirectResponse(f"{settings.frontend_url}/?error=access_denied")

    flow = _flow(state=state)
    flow.code_verifier = verifier
    flow.fetch_token(authorization_response=str(request.url))
    creds = flow.credentials

    email = get_profile_email(creds)
    cipher = get_cipher()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        db.add(user)

    user.encrypted_access_token = cipher.encrypt(creds.token)
    if creds.refresh_token:  # Google only returns this on first consent / prompt=consent
        user.encrypted_refresh_token = cipher.encrypt(creds.refresh_token)
    user.token_expiry = creds.expiry.replace(tzinfo=timezone.utc) if creds.expiry else None
    db.commit()

    request.session.clear()
    request.session["user_id"] = user.id
    return RedirectResponse(f"{settings.frontend_url}/dashboard")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: UserUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    return user


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}
