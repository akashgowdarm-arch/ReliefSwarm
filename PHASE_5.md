# Phase 5 — Firestore pilot storage (staged, not activated)

This branch adds a bounded compatibility bridge. Firestore is authoritative in opt-in mode and SQLite executes existing SQL against an in-memory copy. All logical tables, including accounts, links, hashed session tokens, stock, requests and audit entries, are committed together under a revision check. The snapshot lives in reliefswarm_pilot/state. Direct client reads/writes must remain denied. This is not a normalized Firestore schema, not horizontally scalable, and not suitable for real emergency data. It is limited to a small training pilot; a 700 KiB compressed/8 MiB uncompressed limit prevents oversized writes. No fallback to local SQLite on cloud failures.

## Deployment gate
- Do not merge or change Render settings until any existing demo data is exported or an empty training restart is accepted. Free Render instance files cannot be retrieved by this connector. CSV export is only relief requests, not a full database backup.
- Confirm the dedicated service account has roles/datastore.user in the correct project; leave Firestore rules in production mode.
- Render secret file: firebase-service-account.json, available at /etc/secrets/firebase-service-account.json. Never commit or paste the credentials into chat.
- Render build command: pip install -r requirements.txt && python -m compileall -q .
- Test with python -m unittest -v test_cloud_store test_api test_v3. These tests mock Firestore; live credentials still need verification.
- Run python check_firestore.py in the Render runtime (isolated probe document; deleted after read/write test).
- Set RELIEFSWARM_STORE=firestore and RELIEFSWARM_ALLOW_BOOTSTRAP=1 for the first controlled start only, after deciding on old demo data. Existing SQLite data is imported only if physically present on the new instance; otherwise the existing seed initialization creates fresh training data. Then disable bootstrap. Keep a single instance.
- Test account creation, private request tracking, inventory allocation, revocation, restart recovery, and provider outages. Never promise zero data loss without a verified backup.
- Firebase Auth identities are separate and are unaffected by a reset of SQLite. Links and app request records are not.

## Approved fresh training start
Use a new, unused local path, e.g. RELIEFSWARM_DB=/tmp/reliefswarm-firestore-bootstrap.sqlite3, so obsolete local demo data is not imported. Startup now runs the isolated Firestore read/write/delete probe in cloud mode. /api/health reports storage and checks the initialized cloud workspace; it returns 503 if unavailable. Disable bootstrap after verifying persistence. Do not delete a cloud state document to reset the demo.
