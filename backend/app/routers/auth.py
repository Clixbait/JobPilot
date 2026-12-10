import logging
from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from google_auth_oauthlib.flow import Flow
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import current_user
from app.hardening import client_ip
from app.models import User
from app.schemas import UserOut, UserUpdate
from app.security import get_cipher
from app.services import demo
from app.services.accounts import delete_user_data
from app.services.gmail import SCOPES, get_profile_email

router = APIRouter(prefix="/auth", tags=["auth"])
audit = logging.getLogger("jobpilot.audit")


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
        audit.warning("login_bad_state ip=%s", client_ip(request.scope))
        raise HTTPException(400, "Invalid OAuth state")
    if "error" in request.query_params:
        return RedirectResponse(f"{settings.frontend_url}/?error=access_denied")

    flow = _flow(state=state)
    flow.code_verifier = verifier
    # Rebuild the callback URL from config: behind a proxy (Vercel -> Railway)
    # request.url has the internal host and http scheme, which oauthlib rejects.
    flow.fetch_token(authorization_response=f"{settings.google_redirect_uri}?{request.url.query}")
    creds = flow.credentials

    email = get_profile_email(creds)
    allowed = settings.allowed_email_set
    if allowed and email.lower() not in allowed:
        audit.warning("login_not_invited ip=%s", client_ip(request.scope))
        return RedirectResponse(f"{settings.frontend_url}/?error=not_invited")
    cipher = get_cipher()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        db.add(user)

    user.encrypted_access_token = cipher.encrypt(creds.token)
    if creds.refresh_token:  # Google only returns this on first consent / prompt=consent
        user.encrypted_refresh_token = cipher.encrypt(creds.refresh_token)
    user.token_expiry = creds.expiry.replace(tzinfo=timezone.utc) if creds.expiry else None
    user.gmail_needs_reconnect = False
    db.commit()

    request.session.clear()  # new session on sign-in (no session fixation)
    request.session["user_id"] = user.id
    audit.info("login_ok user=%s ip=%s", user.id, client_ip(request.scope))
    return RedirectResponse(f"{settings.frontend_url}/dashboard")


@router.post("/demo")
def start_demo(request: Request, db: Session = Depends(get_db)):
    """Sign in to a fresh throwaway account full of sample data."""
    if not get_settings().demo_enabled:
        raise HTTPException(404, "The demo is switched off")
    demo.cleanup(db)
    user = demo.create_demo_user(db)
    request.session.clear()
    request.session["user_id"] = user.id
    audit.info("demo_started user=%s ip=%s", user.id, client_ip(request.scope))
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: UserUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    return user


@router.delete("/me")
def delete_account(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Delete the account and everything stored for it, and revoke Gmail access."""
    token = None
    stored = user.encrypted_refresh_token or user.encrypted_access_token
    if stored:  # demo accounts have no Google token
        try:
            token = get_cipher().decrypt(stored)
        except RuntimeError:
            pass
    if token:
        try:  # best effort: the data is deleted either way
            httpx.post("https://oauth2.googleapis.com/revoke", data={"token": token}, timeout=10)
        except httpx.HTTPError:
            pass
    uid = user.id
    delete_user_data(db, user)
    db.commit()
    audit.info("account_deleted user=%s ip=%s", uid, client_ip(request.scope))
    request.session.clear()
    return {"ok": True}


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}
