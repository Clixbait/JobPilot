# JobPilot

**An AI assistant that runs your job search inbox.** JobPilot connects to Gmail, classifies recruiter emails (interviews, assessments, offers, rejections, outreach), keeps an application tracker up to date automatically, drafts replies, and automatically follows up on applications that go quiet, including finding the company's careers inbox and sending your resume with a tailored cover letter.

[![CI](https://github.com/Clixbait/JobPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/Clixbait/JobPilot/actions/workflows/ci.yml) ![stack](https://img.shields.io/badge/Next.js-15-black) ![stack](https://img.shields.io/badge/FastAPI-Python-009688) ![stack](https://img.shields.io/badge/PostgreSQL%20%2F%20SQLite-336791) ![stack](https://img.shields.io/badge/Gmail%20API-OAuth2-red)

## Features

- **Inbox triage**: LLM classifies emails into 8 job-search categories, extracting company and role.
- **Free pre-filter + token trimming**: rule-based checks skip receipts, login codes, newsletters and social notifications before they reach the AI (anything mentioning jobs, from a job site/hiring platform, or in a tracked thread always goes through). Emails that do go to the AI have quoted replies and legal footers stripped. Monthly AI usage (tokens and optional cost estimate) is shown in Settings.
- **Auto-updating tracker**: emails roll up into applications that move through Lead → Applied → Followed up → Assessment → Interview → Offer / Rejected.
- **Source categories**: each application is tagged Seek, LinkedIn, Indeed, GradConnection, Prosple, Company site or Other (detected from the sender domain), with filter tabs and per-source follow-up switches (Seek off by default, since job-board applications often can't be followed up with the employer).
- **AI reply drafts**: one click writes a reply and saves it as a Gmail draft in the same thread.
- **Automatic follow-ups**: if an application hears nothing back for N days (default 3), JobPilot writes a follow-up:
  - **In the same thread** when the company emailed you from a real address.
  - **To the company's careers/HR inbox** when it only came from a no-reply or applicant-tracking-system address (Workday, Greenhouse, Lever...). The address is looked up with Hunter.io, and the email gets your **resume + an AI-tailored cover letter PDF** attached.
  - Saved as Gmail drafts by default; optional auto-send. When a follow-up goes out, the card moves to **Followed up**: instantly with auto-send, or within moments of you hitting Send in Gmail (checked when you return to the tab and every 3 minutes in the background). Follow-ups you write by hand in the same thread count too.
- **Background scheduler**: syncs the inbox and processes due follow-ups every 30 minutes.
- **Built for lots of applications**: compact drag-and-drop board with collapsible, independently scrolling columns, a sortable list view, search (press `/`), and a side panel with each application's details and emails.
- **Upcoming**: interview times and assessment deadlines are pulled out of your emails by the AI (resolving "next Tuesday at 2pm" against the email's date, in Sydney time), alongside follow-ups due and drafts waiting to be sent. One click adds an event to Google Calendar.
- **Insights**: applications per week, a funnel, response rate by job source, whether following up gets more replies, and how long companies typically take to reply. Charts have hover tooltips and a table view.
- **Light / dark / system theme**: the dark theme is generated from Tailwind's palette (`frontend/scripts/gen-dark-theme.mjs`) by mirroring each colour scale, so every component gets a dark version without duplicate styles.
- **Browser extension**: one click on a Seek, LinkedIn, Indeed or careers-site job ad saves it to your board with the link and description. It reads the page's schema.org `JobPosting` data (falling back to site-specific readers), spots jobs you've already saved, and authenticates with a revocable, hashed personal access token that can only add applications. See [extension/README.md](extension/README.md).
- **Try the demo**: one click from the landing page signs a visitor into their own throwaway account full of realistic sample data (fictional companies), so anyone can explore the board, agenda and insights without Gmail. Demo accounts can't sync, draft or send, never reach the AI or Hunter, and are deleted after 24 hours.
- **Manual applications**: add jobs you applied for on a website, with an optional job description for better cover letters.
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
    sync.py          Gmail → classifier → tracker
    followups.py     due detection, follow-up + cover letter writing, draft/send
    contacts.py      reply-address checks, Hunter.io careers-inbox lookup
    documents.py     resume upload/parsing, cover letter PDF
    sources.py       Seek / LinkedIn / Indeed / company detection
    events.py        dates from emails, Upcoming agenda, Google Calendar links
    insights.py      stats for the Insights panel
    prefilter.py     free pre-filter + email trimming before the AI
    usage.py         records AI token usage per user and purpose
  scheduler.py       APScheduler job: sync + follow-ups every N minutes
  migrate.py         runs Alembic migrations on startup (adopts pre-migration databases)
  schema_upgrade.py  legacy: only used when adopting an old database
migrations/          Alembic environment + versioned schema changes
  security.py        Fernet encryption for OAuth tokens
frontend/
  app/               landing page + dashboard
  components/        StatsBar, Tracker (kanban), Inbox
```

## Security

Email is untrusted input from strangers, and the app holds access to a mailbox, so security is built into the design. Full threat model: [SECURITY.md](SECURITY.md).

| Risk | Mitigation |
|---|---|
| Token theft from the DB | OAuth access/refresh tokens encrypted at rest with Fernet (AES + HMAC); revoked with Google when an account is deleted |
| Over-privileged access | Only `gmail.readonly` + `gmail.compose`; follow-ups are Gmail drafts unless the user opts in to auto-send |
| OAuth CSRF / code interception | `state` checked against the signed session; PKCE code verifier; fresh session on every sign-in |
| Cross-site request forgery | `SameSite=Lax`, `__Host-` session cookie, plus an Origin check that refuses writes from other sites |
| Clickjacking, XSS, sniffing | Strict Content Security Policy, `frame-ancestors 'none'`, `nosniff`, HSTS; React escapes all email content |
| Abuse and brute force | Per-IP rate limits (tighter on sign-in and demo creation), request size limits, a per-user daily AI cap, and an invite list |
| Prompt injection in emails | Email wrapped in randomised boundary tags; model told content is data; heuristic detector flags suspicious emails; the LLM has no tools |
| Malicious model output | Classifier output validated against a strict schema (unknown → `not_job`, fail closed); links stripped from generated replies |
| Hallucinated or wrong recipients | The LLM never chooses an address. Recipients come from the company's own emails, the user, or Hunter.io's role-based addresses |
| Malicious uploads | Resume must be a real, unencrypted PDF under 5 MB and 10 pages; parser errors are contained |
| Misconfiguration | The backend refuses to start in production with weak or missing secrets; API docs are hidden in production |
| Vulnerable dependencies & leaked secrets | CI runs pip-audit, npm audit, Bandit and gitleaks (full history) on every push; Dependabot opens weekly update PRs |
| Data minimisation | Full email bodies aren't stored, only a short snippet; demo accounts never touch Gmail or the AI and are deleted after 24h |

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
- Optional: `LLM_PRICE_INPUT_PER_M` / `LLM_PRICE_OUTPUT_PER_M` (your model's USD price per million tokens) to show an estimated monthly cost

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

### Follow-ups setup
1. Get a free API key at <https://hunter.io> → **API** and add `HUNTER_API_KEY=` to `backend/.env` (optional; without it, cards ask you for a contact email instead).
2. In the dashboard open **Settings**, set your name, upload your resume (PDF) and pick how many days to wait.
3. Leave **Auto-send** off at first and check the drafts in Gmail. Turn it on once you trust them.

Follow-ups run automatically every 30 minutes while the backend is running, or press **Run follow-ups**.

### Optional: PostgreSQL
```bash
docker compose up -d db
```
Then in `backend/.env`:
`DATABASE_URL=postgresql+psycopg://jobpilot:jobpilot@localhost:5432/jobpilot`

## Database migrations

The schema is managed with [Alembic](https://alembic.sqlalchemy.org/). The backend applies any pending migrations automatically when it starts, so after pulling an update you just restart it.

Changing the schema:
```bash
cd backend && source .venv/bin/activate
# 1. edit app/models.py
alembic revision --autogenerate -m "add salary to applications"
# 2. read the generated file in migrations/versions/ and fix anything autogenerate missed (renames, data changes)
alembic upgrade head        # or just restart the backend
alembic check               # confirms models and migrations agree
```
Databases created before migrations existed are detected on first start, brought up to the baseline without touching any data, and marked as migrated. On SQLite, migrations use Alembic's batch mode (SQLite can't alter most columns in place); on PostgreSQL they run as normal `ALTER TABLE`s.

## Deploying
Production runs on **Vercel** (frontend), **Railway** (FastAPI in Docker) and **Neon** (PostgreSQL). Step-by-step guide: [DEPLOY.md](DEPLOY.md).

- **Same-origin API**: Next.js proxies `/api/*` to the backend, so the session cookie is first-party (no third-party cookie issues on Safari/iOS) and there's no CORS to manage.
- **Invite list**: `ALLOWED_EMAILS` limits who can sign in; anyone else gets a friendly "not invited" page.
- **Background jobs**: sync, follow-ups and date rescans run in a worker thread and return `202`, and the dashboard polls for the result, so slow Gmail/AI calls never hit proxy timeouts.
- **Expired Google access** (7 days in Google's testing mode) shows a one-click *Reconnect Gmail* banner instead of failing silently.
- **Per-user AI cap** (`AI_DAILY_CALL_LIMIT`), resumes stored in the database (no disk needed), account deletion that also revokes Google access, and privacy / terms pages.

## Tests
```bash
cd backend && source .venv/bin/activate && pytest -q
# also run the PostgreSQL tests against a local database:
TEST_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/jobpilot pytest -q
```
**CI** (GitHub Actions, every push and pull request): backend tests on SQLite and on a real PostgreSQL 16 service, migrations checked against the models and run down and back up on Postgres, a frontend type check and production build, and a Docker build of the backend image.

Covers database migrations (fresh install, adopting old databases without data loss, future migrations on SQLite), prompt-injection guards, token encryption, classifier validation/fail-closed behaviour, link stripping, the tracker status pipeline, and the follow-up engine (due rules, recipient selection, attachments, auto-send, per-run caps) using fake Gmail/LLM/Hunter clients.

## Roadmap
- [x] Background sync worker
- [x] Automatic follow-ups with resume + cover letter
- [ ] Cover letter / outreach generator from a job ad + resume
- [x] Alembic migrations
- [x] Deploy (Vercel + Railway + Neon) with HTTPS
- [ ] Outlook / Microsoft Graph support
