# Security

JobPilot holds delegated access to people's Gmail and feeds email written by strangers to an LLM, so it's built assuming every email is hostile and every request might be forged.

## Reporting a vulnerability

Please don't open a public issue. Email the maintainer (the contact address on the app's privacy page) with the details and steps to reproduce. You'll get a reply within a few days.

## What's being protected

| Asset | Why it matters |
|---|---|
| Google OAuth refresh tokens | Long-lived access to someone's mailbox |
| Email metadata and snippets | Personal, and reveals someone's job search |
| The ability to send email as the user | Could be abused for spam or phishing from a real address |
| Resumes | Personal details |
| API credit (OpenAI, Hunter) | Costs money if abused |

## Threat model

**1. Someone steals the database.**
Refresh and access tokens are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) using `TOKEN_ENCRYPTION_KEY`, which lives only in the backend's environment, never in the database. Email bodies aren't stored, only a short snippet.

**2. A website tries to act as a signed-in user (CSRF).**
The session cookie is `HttpOnly`, `Secure`, `SameSite=Lax` and uses the `__Host-` prefix, so no subdomain can set or overwrite it. On top of that, every POST, PATCH and DELETE whose `Origin` or `Referer` isn't JobPilot's own site gets a 403 (`app/hardening.py`). The OAuth flow checks a `state` value bound to the session and uses PKCE.

**3. Someone injects script or frames the app (XSS, clickjacking).**
React escapes all rendered text, including email subjects and snippets, and the app never renders email HTML. The frontend sends a Content Security Policy that only allows its own scripts, styles and API, blocks plugins, and forbids framing. The API answers with `default-src 'none'`, `nosniff` and `Cache-Control: no-store`.

**4. An email tries to hijack the AI (prompt injection).**
Email content goes to the model inside randomised boundary tags, with instructions to treat it as data. The model has no tools and can't send anything. Its output is validated against a strict schema, and anything unexpected falls back to "not a job email" (fail closed). Links are stripped from generated replies. A heuristic flags emails that look like injection attempts so the user sees a warning. The model never chooses recipients: addresses only ever come from the company's own emails, the user, or Hunter.io.

**5. Someone hammers the API or racks up costs.**
Per-IP rate limits apply: 300 requests a minute generally, 5 demo accounts an hour, and 20 sign-ins per 10 minutes. Bodies over 1 MB are rejected (6 MB for resume uploads). Each user has a daily AI call cap and a per-user job lock. Sign-in is limited to Google test users and an optional invite list. Demo accounts can't reach Gmail, the AI or Hunter, are capped at 200 at a time, and are deleted after 24 hours.

**6. A malicious file is uploaded.**
Resumes must start with the PDF magic bytes, be under 5 MB and 10 pages, and not be encrypted. Parser failures become a friendly 422 instead of a crash. Files are stored as bytes in the database, never on a web-served path.

**7. The server is deployed with a bad config.**
In production (`BACKEND_URL` is https) the backend refuses to start if `SESSION_SECRET` is short or the default, if `TOKEN_ENCRYPTION_KEY` isn't a valid Fernet key, or if `FRONTEND_URL` isn't https. The interactive API docs (`/docs`, `/openapi.json`) are switched off in production, and the `Server` header is removed.

**8. A dependency ships a vulnerability, or a secret gets committed.**
Every push runs pip-audit, `npm audit`, Bandit (Python static analysis) and gitleaks over the whole git history. Dependabot opens weekly update pull requests, and CI tests each one.

## Audit log

Security events are logged to `jobpilot.audit` (visible in Railway's logs) with the user ID and IP, never email content: sign-ins, rejected OAuth state, uninvited sign-in attempts, demo creation, account deletion, blocked cross-site requests and rate limiting.

## Known limitations

- **Per-IP limits can be sidestepped by calling the Railway URL directly** with a forged `X-Forwarded-For`. Through the website it's reliable, because Vercel overwrites that header. Per-user limits (the AI cap and job locks) still apply either way.
- **The CSP allows inline scripts**, because Next.js boots static pages with small inline scripts. Everything else in the policy is strict. Moving to per-request nonces would remove this at the cost of server-rendering every page.
- **Rate limits are in memory**, so they reset on deploy and only work with a single backend instance (which the scheduler requires anyway).
- **The app is unverified by Google.** It runs in Google's testing mode (up to 100 named test users, and sign-ins expire after 7 days) because verifying restricted Gmail scopes needs a paid third-party security assessment.
