# Clickable synthetic prototype

Open index.html locally or run python -m http.server 8001 in this directory and visit http://localhost:8001. No install, backend or external dependencies. Landing → recruitment/login demo → director tutorial → mandatory demo rules → room → sealed dossier → simulate release → five sample accepts → outro. Phone, board, standings and simplified native preview are navigable. Reset starts a new in-memory demo. No real authentication, flag checking, persistence, native CTFd theme, staff authorization or actual security implemented in this HTML; do not deploy it as event platform. It is an executable visual reference for E01/E02 and later features. All assets generic and editable. A builds real APIs; B ports layout into CTFd plugin using the contracts.

## EPIC-01 plugin shell preview

With Jinja2 installed, run `python tests/kn1ghts/ui/preview.py` from the repository root. Open `http://127.0.0.1:8002/` for the landing page or `http://127.0.0.1:8002/room` for the room. This loopback-only harness renders the plugin templates against a synthetic bootstrap response. Native account and scoreboard links are placeholders in this harness.

For Chromium coverage, install Playwright and Chromium, then run `node tests/kn1ghts/ui/smoke.cjs` from the repository root. Set `KN1GHTS_CHROMIUM` for a custom executable or `KN1GHTS_SCREENSHOTS` to capture the four desktop/mobile views. The test intercepts the documented bootstrap request and serves synthetic data, so it does not need authentication or a running CTFd stack.

Developer A mounts `kn1ghts/landing.html` and `kn1ghts/room.html` through the feature-flagged blueprint, keeps the room behind server-side authorization, and serves plugin assets at `/plugins/kn1ghts/static` (or supplies the root-relative `kn1ghts_static_url` template value with no trailing slash). The live adapter calls the same-origin `GET /api/v1/kn1ghts/bootstrap` endpoint with the current CTFd session. It expects the success envelope and event fields in the implementation contract. Native links use CTFd's Flask routes.

## EPIC-11 synthetic rehearsal

Use a disposable local checkout and synthetic files only. The rehearsal starts a fresh loopback CTFd and SQLite fixture per flow. It exercises real sessions, APIs, browser views and the artifact worker. The Linux runner and gateway have a separate test because the Windows fixture queues instances without provisioning a container.

### Run the browser suites

Install the repository's Python requirements and make the existing Playwright package available to Node. Install the matching Playwright browsers with `npx playwright install chromium firefox`. The commands below leave screenshots and server logs under the chosen evidence directory.

```sh
python tests/kn1ghts/ui/rehearse.py --browser chromium --evidence /path/to/evidence
python tests/kn1ghts/ui/rehearse.py --browser firefox --evidence /path/to/evidence
```

Repeat `--flow` to select scenarios. The available flows are `native-navigation`, `auth`, `completion`, `fair-play`, `phone`, `author`, `progression` and `resources-queued`. Use `KN1GHTS_CHROMIUM` to select a Chromium executable when needed. For independent failure and recovery tests, select the engine with `KN1GHTS_BROWSER` and run `smoke.cjs`, `onboarding.cjs`, `dossier.cjs`, `challenge.cjs`, `resources.cjs` and `waves.cjs` from `tests/kn1ghts/ui/`. They serve synthetic responses and need no running CTFd.

### Participant walkthrough

1. Visit `/kn1ghts/` while the event is upcoming. Observe the countdown and confirm that reaching zero refreshes bootstrap. Open the event from the fixture and check the server-confirmed status.
2. Use recruitment to register. Advance the director briefing with Enter, then accept the current rules explicitly. Create a team and have another account join it. Enroll a second team and use the phone tests to cover teams of one, two and three.
3. From the detective room, open the dossier desk and use the keyboard to inspect an available stage. Submit synthetic evidence, confirm the next stage becomes available, then switch modes and verify shared progress and one score per solve.
4. Request an artifact, download it in both modes, and compare the bytes with a teammate and another team. Queue a private instance and confirm its instance and generation survive the mode switch. Check withdrawal removes resource access. Use the Linux gateway run below for the authorized launch and stop.
5. Open the phone inbox after staff publish a team message. Check its unread count, scope, read state after reload and safe navigation back from native CTFd.
6. Review the leaderboard during live scoring, freeze, release and final publication. Open the Wanted board to distinguish an ordinary points penalty from an adjudicated disqualification. Submit an appeal from the affected team. After reversal, verify correction and restored values in native and immersive standings.
7. Confirm that a future required mission or a closed final-release gate keeps the ending unavailable. After completing the designated set, resume the outro, advance a checkpoint, simulate a lost response, and reload. Use a teammate to verify explicit skip. Completed and skipped sessions stay terminal.
8. At cutoff, verify both submission endpoints refuse attempts and the dossier shows the closed-event restriction. Observe provisional standings until the closing transaction commits. Check the final report and score against the native standings API.

### Staff walkthrough

1. Sign in as an operator and open `/kn1ghts/admin`. Load a draft wave, inspect the participant preview, and exercise schedule, reschedule, cancel, publish and withdrawal using the synthetic revisions. Check stale revisions reload safely.
2. Preview a team announcement, confirm it, then publish a revised message. Use the separate participant accounts to verify audience scope and unread behavior.
3. Give an author a scoped training grant. Open the author workspace, reorder stages, validate the draft, attach a synthetic asset and inspect the saved preview. Submit to the operator queue. Switch to a different operator for approval and publish through the wave workflow.
4. Submit a private Fair Play proposal and use an independent reviewer to publish it. Verify the pending appeal, review decision and correction. From Standings publication, inspect the live and frozen projections and release or finalize when permitted.
5. Configure the selected mission revisions and final-release gate through the existing organizer endpoint `GET/POST /api/v1/kn1ghts/staff/completion`, using the authenticated staff session and CSRF header. There is no completion editor in the current staff console. The completion rehearsal checks that unpublished requirements and a closed gate hold the outro, and that opening the gate for the published set permits it. Run the closing worker and verify the cutoff snapshot.

### Linux runner handoff and evidence

On the disposable, open Linux Docker event, start with a fresh database and run `resources-live.cjs` with `KN1GHTS_ORIGIN` set to its loopback platform URL. Leave `KN1GHTS_QUEUE_ONLY` and `KN1GHTS_ARTIFACTS_ONLY` unset. Check ready, authorized browser open, evidence and stop in addition to the platform checks. Record the commit, engine and sanitized result with Developer A. [Linux backend rehearsal](https://github.com/Kn1ghts-Org/ctfd-locked/pull/32)

The viewport audit covers 320, 375, 768, 1024, 1440 and 1920 CSS pixels. It measures native navbar contrast and loopback navigation time, and checks keyboard operation, Escape focus restoration, reduced-motion layouts, and a short 768 CSS pixel viewport at 2× device scale as a 200% reflow test. These timings describe the fixture. The browser surface checks use synthetic markers in delivered HTML, JavaScript, API read responses and browser storage. The route matrix and the Linux runner evidence remain separate from the browser checks.

### Defects found and disposition

| Finding                                                                                                                 | Disposition                                                                                                                                                                 |
| ----------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A long native event title pushed navigation controls beyond the viewport at 768 px.                                     | Use the native Bootstrap collapse layout through tablet widths, retain the full event name for assistive technology, and keep the compact menu scrollable at short heights. |
| Native account controls could announce duplicate labels, and some icon-only controls lacked a reliable accessible name. | Use the existing translated labels for account, language and theme controls.                                                                                                |
| A long team name could split rank headings and score digits.                                                            | Wrap only the team-name column.                                                                                                                                             |
| Escape from the read-only rules dialog could activate the room shortcut underneath it and lose focus.                   | Keep Escape in the open dialog and return keyboard focus to the rules button.                                                                                               |

In one Windows loopback matrix run, first-byte times were 46–113 ms in Chromium and 47–160 ms in Firefox. Sampled native navigation text contrast was at least 5.66:1 in both. These are local samples, with no production latency or whole-interface accessibility claim.
