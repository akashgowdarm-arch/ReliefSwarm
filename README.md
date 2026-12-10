# ReliefSwarm — AI-powered emergency response and supply chain logistics swarm

**Hackathon training prototype · Bengaluru, Karnataka, India.** Not an emergency service. Never use for actual dispatch, navigation or sensitive real-world records. In a real emergency in India call 112.

## Live demonstration

Public website: https://reliefswarm-akash.onrender.com/

| Workspace | Link | Access |
| --- | --- | --- |
| Community relief requests and tracking | [Open](https://reliefswarm-akash.onrender.com/) | Public training portal |
| Firebase account | [Open](https://reliefswarm-akash.onrender.com/auth) | Email/Google sign-in |
| Command center | [Open](https://reliefswarm-akash.onrender.com/operator) | Operator password |
| Live intelligence | [Open](https://reliefswarm-akash.onrender.com/intelligence) | Operator |
| Seven-agent review | [Open](https://reliefswarm-akash.onrender.com/swarm) | Operator |
| Geographic route planner | [Open](https://reliefswarm-akash.onrender.com/map) | Operator |
| NGO and driver workspace | [Open](https://reliefswarm-akash.onrender.com/partners) | Approved individual partner account |

Free Render instances may sleep; the first request after inactivity can be slow. Credentials must be supplied privately by the project owner, never committed or published.

## Challenge and solution

ReliefSwarm brings together emergency supply requests, stock, vehicle availability, weather, road-network estimates and specialist AI recommendations in a single training workspace. The operator can plan, approve simulated release and confirm delivery. It does not independently authorize real-world dispatch.

Seven sequential Gemini specialist calls share a bounded workspace snapshot and prior findings: weather intelligence, emergency demand, inventory analysis, fleet management, route intelligence, swarm coordination and safety supervision. Reviews can be paused and resumed within their session and retention window. Responses are structured, validated and budget-limited. The seven agents are advisory; existing deterministic training workflow performs state changes separately.

## Technology

- Python HTTP backend, HTML/CSS/JavaScript frontend; responsive operator, community and partner interfaces.
- Firebase Authentication and server-controlled partner roles.
- Firestore-backed bounded snapshot persistence bridge; SQLite executes existing SQL in memory. Transaction revision checks prevent overwriting a newer snapshot. This is a single-instance pilot, not a scalable native Firestore schema.
- Gemini API (default gemini-2.5-flash), with separate specialist requests.
- Open-Meteo model estimates and optional WeatherAPI.com fallback; source, timestamps, unavailable/stale status.
- Leaflet and OpenStreetMap geographic map; OpenRouteService via HeiGIT for candidate road geometry, distance, estimated car driving duration and alternatives.
- Browser geolocation for consenting drivers during an assigned training mission; operator polling every 15 seconds, stale markers omitted. Browser background tracking is not guaranteed.
- GitHub and free Render hosting.

## Demonstration sequence

1. Sign in to the operator command center. Show training requests, inventory and fleet.
2. Sign in as an approved NGO in a separate browser profile and create a training relief request. Keep its private tracking code secret.
3. Return to the operator workspace. Plan a request and approve simulated release using the available workflow controls.
4. Open Live Intelligence to show four pilot weather zones: Hebbal, Whitefield, Silk Board, JP Nagar.
5. Open the route planner and compare North relief hub to Whitefield. Show road geometry, candidate distance and travel duration. Never label routes disaster-safe.
6. Open the seven-agent review. Show completed specialist findings and safety supervisor; a fresh full run consumes seven model requests and is subject to quota.
7. Optional device test: sign in as a driver assigned to an active mission in a separate mobile browser, explicitly allow GPS, check the operator map, stop sharing afterward. Driver arrival report is distinct from operator confirmation of simulated delivery.

## Verification evidence as of 10 December 2026

- Live Render deployment, Firebase login, Firestore read/write preflight and restart, NGO request creation, approved driver account creation, seven completed live Gemini stages, four-zone Open-Meteo readings and two real route candidates were demonstrated.
- North relief hub to Whitefield returned 22.6 km / 30.9 min and 24.9 km / 33.5 min in one training test. These are historical demo outputs, not current travel estimates.
- Live device GPS submission, full delivery confirmation flow, WeatherAPI fallback live response, accessibility, load testing and independent security audit are not yet verified.
- [Latest application regression workflow](https://github.com/akashgowdarm-arch/ReliefSwarm/actions/runs/48518069746) passed. Mocked external-provider tests do not replace live browser/device tests.

## Local development

Python 3.10+; Python 3.12 is used in CI. Run in the repository root:
```sh
python -m pip install -r requirements.txt
python run.py
```
Open http://127.0.0.1:8000. Local storage defaults to SQLite. Set a strong operator password using `RELIEFSWARM_PASSWORD` if needed. Do not use real personal records or publish credentials.

```sh
python -m unittest -v test_routing test_weather test_swarm test_cloud_store test_api test_v3
node --check static/route-map.js
node --check static/workspace.js
node --check static/swarm.js
```

## Render configuration (existing free training deployment)

Build: `pip install -r requirements.txt && python -m compileall -q .`
Start: `python run.py`
Health endpoint: `/api/health`

Keep credentials exclusively in server environment variables or secret files. The hosted demo uses `RELIEFSWARM_STORE=firestore`, `RELIEFSWARM_ALLOW_BOOTSTRAP=0` after initialization, `RELIEFSWARM_PRODUCTION=1`, a strong `RELIEFSWARM_PASSWORD`, the actual HTTPS `PUBLIC_ORIGIN`, `RELIEFSWARM_DB`, `GOOGLE_APPLICATION_CREDENTIALS`, `GEMINI_API_KEY`, `WEATHERAPI_KEY`, and `ORS_API_KEY`. Optional `GEMINI_MODEL` and authorized `OSRM_BASE_URL` are supported. See PHASE_5.md for storage initialization and limitations. Do not reset the cloud document or enable bootstrap casually. No paid services are required for the current small demo; provider terms and quotas apply.

## Security and limitations

Operator uses a shared password; partner roles are server-controlled. Password hashing, session cookies, same-origin request validation, revocation, input validation, rate limits and audit events are implemented. This is not a security-audited production emergency service. Firestore pilot storage is bounded, not horizontally scalable, and requires backup/restore planning. No verified official disaster alerts, road closures, flood depths, live traffic, real emergency organization integration or guaranteed background GPS. AI recommendations never authorize real dispatch. Weather estimates and GPS are not independently verified evidence of safe conditions.

Provider attribution: OpenStreetMap contributors, Leaflet, openrouteservice/HeiGIT, Open-Meteo and its underlying data providers, WeatherAPI.com, Google Firebase and Gemini.

## Final submission improvements (10 December 2026)

The deterministic planner now prioritizes Critical → High → Normal, using FIFO within each priority and best-fit vehicle selection. Existing proposals consume planning capacity (not physical stock), preventing duplicate vehicle proposals and cumulative stock overcommit. Cancelled proposals release planning holds; actual allocation remains transactional and requires operator approval. External weather, AI and routing requests run after the cloud database context is closed, so provider latency does not hold the serialized SQL bridge lock. Repeated driver arrival reports are idempotent. The community portal script is external and the default CSP disallows inline scripts. Operator navigation now directly exposes the live map and seven-model workflow. These changes are covered by the main-branch regression workflow and added invariant tests; no production certification is implied.

Run the complete test suite using `python -m unittest discover -v`. All development commits are retained in `main`; the hackathon requires a single branch.

## Distinctive feature: Resilience Lab

[Try the public experiment](https://reliefswarm-akash.onrender.com/lab) without an operator password. A user can choose a fictional corridor closure, vehicle outage, stock shortage or combined disruption and add a custom relief request. The server runs the same priority/best-fit planner twice on isolated seed copies, then compares planned and waiting requests, critical coverage, supply holds and per-request explanations. It makes no external API calls or live database changes. This is an explainable what-if training feature, not a Gemini call or disaster-safe route prediction. The actual seven-stage Gemini review and authenticated operational workflow remain separate.

### Evaluation alignment and assumptions

- Smart dynamic assistant: seven sequential Gemini specialists plus deterministic counterfactual planning.
- Logical decisions from user context: scenario, zone, supply, priority and quantity change the computed proposals; reasons and constraints are visible.
- Practical usability: public sandbox, private role-based workspace, request tracking and source-labelled weather/routing.
- Maintainability: isolated planner and experiment modules, input validation, discoverable regression suite and documented training assumptions.
- Efficiency: bounded seed, no provider calls for experiments, no Firestore reads/writes, same planning engine reused.
- Accessibility: labelled controls, keyboard focus, status announcements, semantic tables and responsive layout; independent accessibility audit remains pending.
