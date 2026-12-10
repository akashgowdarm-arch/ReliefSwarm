# ReliefSwarm 3.0 — connected training pilot

**Not an emergency service.** Do not use for actual rescue dispatch, navigation, or sensitive real-world records. Existing requests, stock, vehicles, and road closure scenarios are seeded training data. The live advisory integrations never approve dispatch. In an actual emergency use official emergency services.

## Start locally (no Antigravity needed)
Requires Python 3.10+. Extract ZIP, open a terminal in this folder and run `python run.py` (Windows: double-click `start-windows.bat`). Open http://127.0.0.1:8000. The operator password is printed in the terminal unless set as an environment variable. For a stable password set `RELIEFSWARM_PASSWORD` before startup. Existing v2 SQLite data can be migrated by pointing `RELIEFSWARM_DB` at a **backup copy** of the old file; new partner tables are created on startup.

Pages: `/` community requests & tracking; `/operator` operations; `/intelligence` weather, GPS, AI advisory, candidate routing, partner provisioning; `/partners` NGO and driver sign-in.

## Demonstration
1. Sign in at `/operator`, open Live intelligence, create an NGO username and a strong temporary password.
2. In a separate browser profile sign in at `/partners` as the NGO, submit a request and keep its private tracking code.
3. Operator plans the request, notes the proposed vehicle ID and creates a driver account assigned to that vehicle. Operator approves a **simulated** release.
4. Driver signs in using another browser profile and chooses Start location sharing. Allow browser permission; use localhost or HTTPS. Actual coordinates and accuracy are transmitted only during an active assigned training mission. The operator sees updates on the intelligence page, with an external map link. Stop sharing removes the last position. Do not share another person's location without consent. Browser background tracking is not guaranteed. GPS is device-reported, not proof of presence.
5. Driver reports arrival; operator verifies and confirms simulated delivery. The NGO can see its request status, and the community tracker shows delivery status.

## Integrations
- Open-Meteo: keyless educational weather adapter for four Bengaluru zones, 5-minute refresh/cache, explicit unavailable/stale status. Weather is modeled and not an official alert. See https://open-meteo.com/en/docs and provider terms before public use. Weather model data from Open-Meteo and its underlying providers including Copernicus where applicable.
- Gemini: obtain a key separately at https://aistudio.google.com/apikey. Set `GEMINI_API_KEY` on the server (never in frontend files or a Git commit). `GEMINI_MODEL` selects a model enabled in your project; default `gemini-2.5-flash` may need changing based on availability. This is one model advisory call with specialist sections, not independent autonomous LLM agents. No private notes, tracking tokens, GPS or credentials are sent. A rate limit restricts model calls; check provider quotas and billing. IDE quota is separate from API quota.
- Optional OSRM-compatible routing: set `OSRM_BASE_URL` to your trusted, authorized server URL; returns road-network distance/time candidates, never verified safe routes. No official hazard or closure feed is connected.

## Tests
`python -m unittest -v test_api test_v3` runs real localhost HTTP tests and mocked provider responses. `node --check static/workspace.js` and `node --check static/app.js` check JavaScript syntax when Node is available. Test evidence in TEST_REPORT.md.

## Deploy (Render, persistent single-instance pilot)
1. Push this folder (not the outer ZIP) to a new GitHub repository. Do not upload runtime databases, `.env`, or keys.
2. Create a Render Python web service linked to the repository. Build command `python -m compileall -q .`; start command `python run.py`; health check `/api/health`. Choose a region appropriate to users. For persistent SQLite use a paid service with a persistent disk mounted at `/var/data`; free web services do not preserve local writes. Do not scale this SQLite implementation horizontally.
3. Set secret environment variables using Render dashboard, not GitHub: `RELIEFSWARM_PRODUCTION=1`, `RELIEFSWARM_PASSWORD` (random 16+ chars), `PUBLIC_ORIGIN=https://<actual-service-name>.onrender.com` (no trailing path), `RELIEFSWARM_DB=/var/data/reliefswarm.sqlite3`, optionally `GEMINI_API_KEY`, `GEMINI_MODEL`, `OSRM_BASE_URL`. Render supplies `PORT`. Wait for healthy deployment, verify HTTPS, account permissions, weather, actual provider call and persistence after restart. Use the URL Render actually assigns.
4. Back up SQLite using SQLite backup API, secure the backups, test restoration and restrict access. No backup automation is included. For a free public disposable demo only, data loss on restart is expected; do not use it for real records.

## Security boundaries and remaining work
Password hashing, session cookies, same-origin JSON checks, role-scoped endpoints, session revocation, bounded HTTP concurrency, rate limits, input checks, audit events, secure cookies/HSTS in hosted mode. This is a hardened prototype, not a security-audited production system. Operator uses a shared single password, no MFA; add a mature identity provider, independent penetration testing, secure proxy-aware rate limits, stronger CSP without inline scripts, monitoring, backup/restore drills, accessibility and real mobile-device testing. GPS records are hidden after mission closure and expired records removed when operator polls; add scheduled retention cleanup before any real deployment. No approved operational disaster feed, verified road closures or official emergency organization integration. Do not deploy as an actual emergency service.

## Firebase sign-in (Phase 4 pilot)
Visit /auth for email/password or Google sign-in. Verified Firebase identities can submit and list personal requests. Approved partners can link an existing operator-provisioned username and password, then open the partner workspace using a short-lived server session. Operator login stays separate. Identity tokens are checked using Google Identity Toolkit accounts.lookup; role assignment remains server-controlled. Web Firebase configuration is public by design. Free SQLite storage may erase links and requests on restart; Firebase accounts remain. Do not use real personal or emergency records. Live provider and browser testing required.
