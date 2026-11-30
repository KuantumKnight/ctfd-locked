# Implementation contract v1

This is the initial design for implementation, not evidence of existing endpoints. A verifies exact imports while implementing each epic. CTFd 3.8.8 and Locked remain authoritative. No replacement authentication, score ledger, assignment or runner. New Python package CTFd/plugins/kn1ghts/; A owns all Python, migrations and tests/kn1ghts/server/. B owns CTFd/plugins/kn1ghts/templates/kn1ghts/, CTFd/plugins/kn1ghts/static/, tests/kn1ghts/ui/ and docs/kn1ghts/prototype/. A owns plugin load/register wiring, native adapters, CI; B does not edit upstream Python or native templates unless A delegates an exclusive file in writing. Native route augmentation via A adapter + B plugin-owned UI extension. Never put draft content under static.

## Existing integration map (verified paths)

- CTFd/plugins/locked/**init**.py load(app), routes.py (download, instance, instance_action, ticket, authorize_gateway, fair_play and admin settings), models.py (Assignment, Artifact, Instance, Grant, Restriction, Incident, Decision, Appeal, Job, State). Add shared entitlement calls at participant delivery/mutation boundaries and worker/gateway rechecks; preserve service auth, team assignments and existing restriction logic.
- CTFd/api/v1/challenges.py: ChallengeList, Challenge, ChallengeAttempt, ChallengeSolves, ChallengeFiles, ChallengeTags, ChallengeTopics, ChallengeHints, ChallengeFlags, ChallengeRequirements, ChallengeRatings, ChallengeSolution. A audits HTTP methods and role exemptions when touching each resource; default deny for unmanaged event challenges when event feature enabled unless explicitly public. Inventory native downloads, hints/unlocks, search, scoreboard, notifications, alternate APIs, admin and runner callbacks during implementing E03–E05; route tests must cover every reachable surface. Never assume a hidden challenge is sufficient authorization.
- docs/LOCKED.md: MariaDB row locking, Redis attempt accounting, separate platform/runner Compose, private management TLS and separate registrable challenge domain. Reuse worker/watchdog and existing service contracts; avoid duplicate score/flag systems.

## Proposed modules (one owner per path)

A: **init**.py, config.py, models.py, migrations/, policy.py, projections.py, api.py, commands.py, onboarding.py, missions.py, waves.py, progression.py, locked_adapter.py, phone.py, fairplay.py, authors.py, completion.py, jobs.py. Organize finer modules as needed; no editing B paths.
B: templates/kn1ghts/{shell,landing,register,login,rules,room,dossier,phone,board,leaderboard,outro,author,admin}.html; static/{css,js,assets,fixtures}/. Build no heavyweight framework unless both agree. JS adapter uses fetch same-origin credentials, CTFd CSRF token, no localStorage for sensitive data; mock adapter only available in standalone prototype or explicit development flag. Render untrusted strings via textContent or approved sanitized markup, no raw HTML interpolation.

## Persistence (proposed names; FK types match CTFd)

| Table               | Fields and constraints                                                                                                                                                                                                                  |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| kn_event            | id PK; start_at/end_at/freeze_at UTC; timezone; enabled; rules_revision_id; completion_revision; version; team_limit default 3                                                                                                          |
| kn_rules_revision   | id PK, event_id FK, sanitized body, digest, published_at; immutable                                                                                                                                                                     |
| kn_user_state       | event_id,user_id composite PK; intro_state not_started/in_progress/completed/skipped; checkpoint; mode native/immersive; outro_state; updated_at                                                                                        |
| kn_rules_ack        | event_id,user_id,rules_revision_id unique; accepted_at UTC                                                                                                                                                                              |
| kn_wave             | id PK,event_id FK; active_revision_id; status draft/scheduled/published/withdrawn; due_at, published_at, withdrawn_at, version                                                                                                          |
| kn_mission          | id PK,event_id FK, author_user_id FK, slug unique per event; active_revision_id; designated_completion bool                                                                                                                             |
| kn_mission_revision | id PK, mission_id FK, revision_no unique per mission; wave_id FK; public teaser JSON (separate), approved dossier sections JSON; status; digest; immutable once published                                                               |
| kn_stage            | id PK, revision_id FK, ordinal positive unique per revision; challenge_id FK unique per revision; required bool; asset/section scope; no duplicate challenge in simultaneously active mission revisions unless explicit approved policy |
| kn_asset            | id PK, immutable digest/version, private object key, mime,size,visibility,scope; index scope; no public manifest of protected entries                                                                                                   |
| kn_announcement     | id/revision unique; audience type/id, body, published_at, expires_at; immutable revision                                                                                                                                                |
| kn_read             | announcement_revision_id,user_id unique; read_at                                                                                                                                                                                        |
| kn_command          | command_key unique, actor_id, operation, target/version, outcome, timestamps; no flags                                                                                                                                                  |
| kn_outbox           | event_id unique, type, resource_id, state, attempts,next_attempt_at; worker deduplicates                                                                                                                                                |
| kn_audit            | id PK, actor, action, resource, before/after version, reason, correlation_id, created_at; append-only app role                                                                                                                          |

Use UTC aware at app boundary and DB-compatible UTC storage; migration constraints/indices on team/resource, wave schedule and event/mission. Use native Solves/score as source of truth: enforce one accepted contribution per team/challenge at authoritative writer using existing uniqueness or transactional row locking + verified unique constraint. Never create shadow points. A documents migration downgrade/backup and validates on MariaDB. Author/staff roles scoped through CTFd plus reviewed grants; no client roles.

## State and transaction rules

Evaluate deny-by-default with principal/session, event enabled/window, rules ack, valid active team/membership, ban/restriction, wave revision, mission stage, action and staff scope. Differentiate read from submit (past accepted stage may remain readable, no new attempts when closed). Authorize listing AND individual IDs, all resource delivery, hints and runner actions. Staff preview is separate mode with no player scoring. Lock ordering event/wave revision → team/scoring identity → challenge/solve; verify actual upstream locking behavior and choose a consistent order in implementation, do not hold DB transaction across runner network request. Recheck eligibility under acceptance transaction; grant creation transactional/outbox where external work follows. Withdrawal atomically invalidates revision, queues revocation/cleanup and denies new delivery immediately. Already issued grants recheck authoritative state or expire within documented bound; never claim deletion from participant device. Jobs unique command key, retries backoff, stale expected version rejects. Commit before sending notification. Cache private no-store; public assets static allowlist. No raw flags in logs, telemetry, issue screenshots or fixtures from live event.

## HTTP contract (all proposed paths under /api/v1/kn1ghts)

JSON success {success:true,data:{...}}; errors {success:false,error:{code,message,request_id}}; HTTP 401 auth, 403 rules/eligible action forbidden, 404 opaque absent/unentitled resource, 409 stale/version or conflict, 422 bad input, 429 rate limited with Retry-After. No private identifiers in errors. Mutations session+CSRF, staff scope, idempotency where required; derive team from session, never trust team_id from player request. Serialize timestamps ISO UTC. B uses these exact shapes in fixture adapter; fields additive only until contract review.
| Method / path | Input | Allowed data / effect |
|---|---|---|
| GET /bootstrap | none | event {name,start_at,end_at,server_now,state}; viewer {authenticated,mode,intro_state,rules_required,team_present}; omit private viewer for anonymous |
| GET /rules | none | active revision id, sanitized body; authenticated |
| POST /rules/accept | revision_id | accepted:true; stale revision 409; never completes intro implicitly |
| PATCH /preferences | mode | persisted mode native/immersive |
| POST /intro | action advance/skip/complete, checkpoint | authoritative intro state; no replay auto |
| GET /missions | cursor optional | items [{slug,title?,teaser?,state,progress?}] curated field allowlist; omit undiscoverable, progress only entitled |
| GET /missions/:slug | none | allowed dossier sections [{id,heading,body,asset_ids}], stages [{ordinal,state,challenge_ref?}], revision; no hidden IDs |
| GET /stages/:ref | none | entitled native challenge id, name, description, points, permitted hint/artifact/instance metadata |
| POST /stages/:ref/attempt | submission, command_key | status correct/incorrect/already_solved, progress_revision; delegate native verification; no flag echo |
| GET /assets/:id | none | private entitled bytes or short-lived grant; no cache |
| GET /team | none | public-safe own team, ordered occupied member links (max 3); no tokens |
| GET /teams | cursor | public approved roster/rank/score only |
| GET /announcements | cursor | items id,revision,title,body,severity,published_at,read,link?; unread count same filter |
| POST /announcements/:id/read | revision | idempotent read:true |
| GET /standings | cursor | public rows, snapshot_at, frozen |
| GET /wanted | cursor | only approved public decisions, status, appeal_status, safe summary |
| GET /completion | none | eligible, completed_count only allowed, outro_state, scene if eligible |
| POST /completion | action skip/complete/checkpoint | eligible user checkpoint only |
| POST /staff/missions | validated draft | staff scoped draft id/version |
| PATCH /staff/missions/:id | expected_version, draft fields | validated draft revision, not live mutation |
| POST /staff/waves/:id/command | action schedule/publish/cancel/withdraw, expected_version, command_key,due_at?,reason | audited transition or 409 |
| GET /staff/preview | revision_id, synthetic persona | isolated safe projection, no scoring |
| POST /staff/announcements | approved body/audience/time | immutable revision |
Fair Play appeal/review and runner endpoints reuse Locked routes; A supplies B exact adapter mappings when implementing E05/E09; no duplicate privileged endpoints. Native team registration/join use upstream paths with atomic max-three policy.

## Minimal synthetic contract example

Anonymous bootstrap event start_at 2026-12-27T03:30:00Z, state upcoming. Authenticated team fixture: slug case-001, teaser "A sealed file has arrived.", wave scheduled → list returns slug, approved title/teaser/state only; after publication detail yields section "Training file" and first stage ref demo-1; later stages generic locked copy, no challenge_ref; successful solve triggers next ref demo-2. Use fake flags only in isolated tests, never static production fixtures.

## Test cases with every slice

Two synthetic teams, anonymous, expired session, participant with unaccepted rules, staff roles, banned/restricted team, scheduled vs published vs withdrawn, locked vs solved stage, retries and concurrent correct submits, membership race, direct native/Locked URLs, cache and HTML/metadata/build scan, private runner ticket after withdrawal, keyboard/mobile and both modes. Assert response exact allowlists, no mutation on denial, no duplicate score, correct next stage only. A owns integration assertions; B owns UI parity and state handling. E11 run full suite, load, restore and mock event, record commit/config and sanitized evidence.
