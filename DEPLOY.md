# Deploying JobPilot

**Neon** (database, free) → **Railway** (backend, ~US$5/mo) → **Vercel** (website, free) → **Google** (allow the new address).
About 30-45 minutes the first time. Do the steps in order: each one needs a value from the one before.

```
browser ──▶ https://YOUR-APP.vercel.app            (Vercel: the website)
               └─ /api/*  ──proxied──▶ Railway       (FastAPI backend + background jobs)
                                          └──▶ Neon   (PostgreSQL)
```
The browser only ever talks to your Vercel address. Vercel forwards `/api/...` to Railway, so the login cookie belongs to one site and works in every browser.

---

## 0. Push the latest code
```bash
cd ~/jobpilot/jobpilot
git add . && git commit -m "Production deploy setup" && git push
```

## 1. Make production secrets
On your laptop (WSL, backend venv active) generate two **new** values. Don't reuse your laptop's ones:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"                               # SESSION_SECRET
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"   # TOKEN_ENCRYPTION_KEY
```
Keep them somewhere safe (e.g. a password manager). If you lose `TOKEN_ENCRYPTION_KEY`, everyone has to reconnect Gmail.

## 2. Neon: the database
1. Sign up at **neon.com** (free, no card).
2. Create a project: name `jobpilot`, Postgres 16+, region **AWS Asia Pacific (Sydney)**.
3. **Connect** → turn **Connection pooling OFF** → copy the connection string. It looks like
   `postgresql://neondb_owner:...@ep-xxxx.ap-southeast-2.aws.neon.tech/neondb?sslmode=require`

   Use the direct (non-pooled) one: the pooled one can break the migrations. JobPilot adapts the `postgresql://` prefix itself.

## 3. Railway: the backend
1. Sign up at **railway.com** with GitHub and choose the **Hobby** plan ($5/mo, includes $5 of usage).
2. **New Project → Empty Project → + Create → Empty Service**. Name it `jobpilot-api`.
3. Open the service → **Settings**:
   - **Source → Connect Repo** → `Clixbait/JobPilot`, branch `main`.
   - **Root Directory** → `/backend` (Railway then finds the `Dockerfile` by itself).
   - **Deploy → Healthcheck Path** → `/health`.
   - **Deploy → Replicas** → keep **1** (the background scheduler must only run once).
4. **Variables** → **Raw Editor** → paste `backend/.env.production.example` and fill it in:
   - `DATABASE_URL` = the Neon string from step 2
   - `SESSION_SECRET`, `TOKEN_ENCRYPTION_KEY` = step 1
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `HUNTER_API_KEY` = same as your laptop's `.env`
   - `FRONTEND_URL` / `BACKEND_URL`: put `https://placeholder.vercel.app` and `https://placeholder.vercel.app/api` for now, and fix them in step 5.
5. **Settings → Networking → Generate Domain**. You get something like `jobpilot-api-production.up.railway.app`. Copy it.
6. **Deploy**. In **Deployments → View logs** you should see `Database: created` and the health check passing.
   Check: open `https://YOUR-BACKEND.up.railway.app/health` → `{"status":"ok"}`.
7. Optional but smart: **Workspace → Usage → set a usage limit** (e.g. $10) so you can never get a surprise bill.

## 4. Vercel: the website
1. Sign up at **vercel.com** with GitHub (Hobby is free).
2. **Add New → Project** → import `Clixbait/JobPilot`.
3. **Root Directory** → `frontend` (framework: Next.js, detected automatically).
4. **Environment Variables** (from `frontend/.env.production.example`):
   - `BACKEND_ORIGIN` = `https://YOUR-BACKEND.up.railway.app` (step 3.5, no trailing slash)
   - `NEXT_PUBLIC_API_URL` = `/api`
   - `NEXT_PUBLIC_CONTACT_EMAIL` = the email you want on the privacy page
5. **Deploy**. Note your address, e.g. `https://jobpilot-clixbait.vercel.app`.
   Check: `https://YOUR-APP.vercel.app/api/health` → `{"status":"ok"}` (that's the proxy working).

## 5. Point the backend at the website
Back in **Railway → Variables**, set:
```
FRONTEND_URL=https://YOUR-APP.vercel.app
BACKEND_URL=https://YOUR-APP.vercel.app/api
```
Railway redeploys automatically.

## 6. Google Cloud: allow the new address
Google Cloud Console → your JobPilot project:
1. **Google Auth Platform → Clients** → your OAuth client → **Authorised redirect URIs** → **Add**:
   `https://YOUR-APP.vercel.app/api/auth/google/callback`
   (Keep the `localhost:8000` one so your laptop still works.) **Save**.
2. **Branding** → App home page `https://YOUR-APP.vercel.app`, privacy policy `https://YOUR-APP.vercel.app/privacy`, terms `https://YOUR-APP.vercel.app/terms`.
3. **Audience** → leave it in **Testing**. Add every friend's Gmail under **Test users** (max 100).

## 7. Try it
1. Open `https://YOUR-APP.vercel.app` → **Connect Gmail** → you'll see Google's "unverified app" screen → **Advanced → Go to JobPilot**.
2. **Settings** → name, About me, upload your resume.
3. **Sync inbox**. It runs in the background, and the message appears when it's done.

It starts with an empty database: your applications rebuild from the last 30 days of Gmail on the first sync. Re-add any manual ones (+ Add application).

## 8. Inviting friends
1. Add their Gmail to **Google → Audience → Test users**.
2. Send them the link. That's it. (`ALLOWED_EMAILS` in Railway is an extra gate for later, if you ever take the app out of testing.)

Tell them:
- Google shows an "unverified app" warning (expected) and **signs everyone out every 7 days** while in testing. JobPilot shows a **Reconnect Gmail** banner when that happens.
- Each person gets up to `AI_DAILY_CALL_LIMIT` AI calls a day, so one heavy user can't use up your OpenAI credit. Also set a monthly budget in OpenAI → Settings → Limits.

---

## Updating
`git push` → Vercel and Railway both redeploy automatically, and database migrations run when the backend starts.

## Troubleshooting
| Problem | Fix |
|---|---|
| Google: `redirect_uri_mismatch` | The URI in step 6.1 must exactly match `BACKEND_URL` + `/auth/google/callback` |
| Google: `403 access_denied` | That Gmail isn't in **Test users** |
| Signed in, but bounced back to the landing page | `FRONTEND_URL`/`BACKEND_URL` in Railway still point at the placeholder, or you're on a different Vercel URL (preview deployments have their own address: use the main one) |
| `/api/health` fails but Railway's `/health` works | `BACKEND_ORIGIN` in Vercel is wrong (no trailing slash; must be https). Redeploy Vercel after changing it |
| Deploy fails on Railway | **Deployments → logs**. Usually a missing variable (e.g. `TOKEN_ENCRYPTION_KEY`) or the Neon pooled URL |
| "Reconnect Gmail" banner | Normal every 7 days in Google's testing mode: click it |
