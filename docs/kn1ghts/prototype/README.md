# Clickable synthetic prototype

Open index.html locally or run python -m http.server 8001 in this directory and visit http://localhost:8001. No install, backend or external dependencies. Landing → recruitment/login demo → director tutorial → mandatory demo rules → room → sealed dossier → simulate release → five sample accepts → outro. Phone, board, standings and simplified native preview are navigable. Reset starts a new in-memory demo. No real authentication, flag checking, persistence, native CTFd theme, staff authorization or actual security implemented in this HTML; do not deploy it as event platform. It is an executable visual reference for E01/E02 and later features. All assets generic and editable. A builds real APIs; B ports layout into CTFd plugin using the contracts.

## EPIC-01 plugin shell preview

With Jinja2 installed, run `python tests/kn1ghts/ui/preview.py` from the repository root. Open `http://127.0.0.1:8002/` for the landing page or `http://127.0.0.1:8002/room` for the room. This loopback-only harness renders the plugin templates against a synthetic bootstrap response. Native account and scoreboard links are placeholders in this harness.

For Chromium coverage, install Playwright and Chromium, then run `node tests/kn1ghts/ui/smoke.cjs` from the repository root. Set `KN1GHTS_CHROMIUM` for a custom executable or `KN1GHTS_SCREENSHOTS` to capture the four desktop/mobile views. The test intercepts the documented bootstrap request and serves synthetic data, so it does not need authentication or a running CTFd stack.

Developer A mounts `kn1ghts/landing.html` and `kn1ghts/room.html` through the feature-flagged blueprint, keeps the room behind server-side authorization, and serves plugin assets at `/plugins/kn1ghts/static` (or supplies the root-relative `kn1ghts_static_url` template value with no trailing slash). The live adapter calls the same-origin `GET /api/v1/kn1ghts/bootstrap` endpoint with the current CTFd session. It expects the success envelope and event fields in the implementation contract. Native links use CTFd's Flask routes.
