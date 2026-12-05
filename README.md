# JobPilot

**An AI assistant that runs your job search inbox.** JobPilot connects to Gmail, classifies recruiter emails (interviews, assessments, offers, rejections, outreach), keeps an application tracker up to date automatically, and drafts replies that are saved to Gmail for you to review. It never sends anything on its own.

![stack](https://img.shields.io/badge/Next.js-15-black) ![stack](https://img.shields.io/badge/FastAPI-Python-009688) ![stack](https://img.shields.io/badge/PostgreSQL%20%2F%20SQLite-336791) ![stack](https://img.shields.io/badge/Gmail%20API-OAuth2-red)

## Features

- **Inbox triage**: LLM classifies emails into 8 job-search categories, extracting company and role.
- **Auto-updating tracker**: emails roll up into applications that move through Lead → Applied → Assessment → Interview → Offer / Rejected.
- **AI reply drafts**: one click writes a reply and saves it as a Gmail draft in the same thread.
- **Analytics**: response rate and interview rate across your applications.
- **Security-first design** (see below).

## Architecture

```
┌──────────────┐   fetch (cookie session)   ┌─────────────────────┐   Gmail API (OAuth2)
│  Next.js UI  │ ─────────────────────────▶ │   FastAPI backend   │ ────────────────────▶ Gmail
│  (React/TS)  │ ◀───────────────────────── │                     │
└──────────────┘                            │  classifier ─┐      │   LLM API
                                            │  drafts ─────┼──────┼──────────────────────▶ Claude / OpenAI
                                            │  tracker     │      │
                                            └──────┬──────────────┘
                                                   │ SQLAlchemy
                                             SQLite / PostgreSQL
```

```
backend/app/
  main.py            FastAPI app, CORS, session middleware
  routers/           auth (Google OAuth), emails (sync, drafts), applications (tracker, stats)
  services/
    gmail.py         Gmail API wrapper (read, create drafts)
    classifier.py    LLM classification with strict schema validation
    drafts.py        LLM reply generation
    guard.py         prompt-injection defences
    tracker.py       email → application status pipeline
  security.py        Fernet encryption for OAuth tokens
frontend/
  app/               landing page + dashboard
  components/        StatsBar, Tracker (kanban), Inbox
```

## Security

Email is untrusted input from strangers, and the app holds access to a mailbox, so security is built into the design:

| Risk | Mitigation |
|---|---|
| Token theft from the DB | OAuth access/refresh tokens encrypted at rest with Fernet (AES + HMAC) |
| Over-privileged access | Only `gmail.readonly` + `gmail.compose` requested; the app only creates drafts and never calls send |
| OAuth CSRF / code interception | `state` checked against signed session; PKCE code verifier |
| Prompt injection in emails | Email wrapped in randomised boundary tags; model told content is data; heuristic detector flags suspicious emails in the UI; LLM has no tools |
| Malicious model output | Classifier output validated against a strict schema (unknown → `not_job`, fail closed); links stripped from generated replies |
| Data minimisation | Full email bodies aren't stored, only a short snippet; bodies are re-fetched when drafting |

## Running locally (Windows + WSL)

### 1. Google Cloud setup (one-off)
1. Go to <https://console.cloud.google.com> → create a project.
2. **APIs & Services → Library** → enable **Gmail API**.
3. **OAuth consent screen** → External → fill in app name/email → add yourself under **Test users**.
4. **Credentials → Create credentials → OAuth client ID → Web application**.
   - Authorised redirect URI: `http://localhost:8000/auth/google/callback`
5. Copy the **Client ID** and **Client secret**.

> The app stays in "Testing" mode (up to 100 test users). Publishing an app that reads Gmail publicly requires Google verification and a security assessment.

### 2. Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```
Edit `.env`:
- `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` from step 1
- `SESSION_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
- `TOKEN_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
- `ANTHROPIC_API_KEY` (or set `LLM_PROVIDER=openai` and `OPENAI_API_KEY`)

Run it:
```bash
uvicorn app.main:app --reload --port 8000
```
Check <http://localhost:8000/docs> for the interactive API docs.

### 3. Frontend (new terminal)
```bash
cd frontend
cp .env.local.example .env.local
npm install
npm run dev
```
Open <http://localhost:3000> → **Connect Gmail** → **Sync inbox**.

### Optional: PostgreSQL
```bash
docker compose up -d db
```
Then in `backend/.env`:
`DATABASE_URL=postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot`

## Tests
```bash
cd backend && source .venv/bin/activate && pytest -q
```
Covers prompt-injection guards, token encryption, classifier validation/fail-closed behaviour, link stripping, and the tracker status pipeline.

## Roadmap
- [ ] Background sync worker (scheduled, instead of the Sync button)
- [ ] Follow-up reminders ("no reply in 7 days")
- [ ] Cover letter / outreach generator from a job ad + resume
- [ ] Alembic migrations
- [ ] Deploy (Vercel + Render/Railway) with HTTPS
- [ ] Outlook / Microsoft Graph support
