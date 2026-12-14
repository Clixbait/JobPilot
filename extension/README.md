# JobPilot browser extension

Save the job ad you're looking at to your JobPilot board in one click. Works in Chrome, Edge and Brave (Manifest V3).

## Install (developer mode)
1. Download `jobpilot-extension.zip` from JobPilot → Settings → Browser extension (or use this folder) and unzip it.
2. Open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and pick the folder.
3. In JobPilot, click **Create token** and copy it.
4. Click the JobPilot toolbar icon → extension settings, paste the token, click **Connect**.

## How it reads a job
Only when you click the toolbar button (`activeTab`), it runs `extract.js` on that tab:
1. schema.org `JobPosting` JSON-LD (Seek, Indeed and most careers sites publish it for Google),
2. site-specific elements (Seek, LinkedIn, Indeed, GradConnection, Prosple),
3. the page title as a last resort.
The ad's HTML is parsed with `DOMParser` (inert: nothing loads or runs).

## Security
- Auth is a personal access token (`Authorization: Bearer jp_…`), never the website's cookie. The server stores only its SHA-256 hash, and it's revocable in Settings.
- Tokens can only add and look up applications (`/extension/*`), not read email or send anything.
- Host access is requested at runtime for your JobPilot site only (`optional_host_permissions`), no blanket access.
- Strict extension CSP: `script-src 'self'`, no remote code.

## Tests
```bash
pip install pytest playwright && playwright install chromium
pytest extension/tests
```

## Packaging
`./extension/pack.sh` rebuilds `frontend/public/jobpilot-extension.zip` (the download in Settings).
