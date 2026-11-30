# KN1GHTS — build bible v2

**Start here.** This is the binding execution plan for two developers. This document, EVENT_CONTRACT, IMPLEMENTATION_CONTRACT, DESIGN_SYSTEM, STORYBOARD and the 11 rewritten epics override inconsistent product choices in the older numbered specs. The numbered security, threat, deployment and author guidance remains applicable where consistent; never weaken 01_NON_NEGOTIABLE_RULES. No separate P0 paperwork sprint. Build a demonstrable feature in every epic, starting with a static prototype. No live event content in this public repo.

## Start today

1. Both check out the merged default branch locked-platform. Open prototype/index.html in a browser (or python -m http.server 8001 from docs/kn1ghts/prototype); click through synthetic onboarding and room. Agree on the scene and navigation; refine while implementing E01.
2. A starts the CTFd-backed read-only bootstrap endpoint and fixture event config; B adapts the reference prototype into a CTFd plugin theme shell. Use the contract, not each other's worktree.
3. Run the existing Locked local stack using ../LOCKED.md (Python 3.11, compose.locked.yml; platform and runner environments separate). Local prototype does not require runner. Integration uses MariaDB/Redis; do not treat SQLite concurrency results as release evidence.
4. Demo E01 together, then E02, etc. No starting the next epic until both sides and their integration pass. No detached design sprint or giant final integration.
5. Keep this directory public-safe: only synthetic fixtures, no live dossiers, challenge names, solves, flags, or private manifests.

## Reading order

- [Event contract](EVENT_CONTRACT.md): exact functional behavior.
- [Implementation contract](IMPLEMENTATION_CONTRACT.md): paths, state, API, integration and invariant tests.
- [Design system](DESIGN_SYSTEM.md), [storyboard](STORYBOARD.md), [asset pack](prototype/assets/README.md): visual source of truth.
- [Epics and story board](GITHUB_PROJECT.md): 11 epics, exactly 5 stories each. Each story has one writer, independent paths, deliverable and executable acceptance.
- Existing [Locked guide](../LOCKED.md), [contracts](../CONTRACTS.md), [validation](../VALIDATION.md).

## Epic order and demos

| Epic | Demo                                                                            |
| ---- | ------------------------------------------------------------------------------- |
| 01   | Landing, badge/login mock, room navigation and synthetic bootstrap              |
| 02   | Register, form team, first-login tutorial, explicit rules, native-mode fallback |
| 03   | Staff publishes a scheduled wave; sealed dossier becomes available              |
| 04   | Correct flag advances exactly one stage, same team state across modes           |
| 05   | Protected downloads and runner instances work without bypassing stages          |
| 06   | Finished dossier experience, assets and mobile/reduced-motion navigation        |
| 07   | Phone shows team links, public teams, announcements and unread state            |
| 08   | Author drafts, previews, validates and publishes multiple missions              |
| 09   | Scoreboard, wanted posters, decisions and appeals                               |
| 10   | Completion and outro, end/freeze behavior and recovery                          |
| 11   | Integrated rehearsal, load/security evidence and release candidate              |

## Work split (binding)

A owns backend, data migrations, registration/route adapters, server tests, integration with CTFd/Locked, and deployment. B owns HTML/CSS/JS, UI tests, accessible interactions, SVG and design assets. A alone edits shared server wiring and existing CTFd/Locked files; B alone edits the plugin templates/static subtree. Contract changes require a separate short agreed commit by A before dependent PRs; B may propose changes as comments. No both editing the same file. Do not create two divergent API implementations.

Branches: epic/01-a and epic/01-b from locked-platform at the same SHA. One PR per story or one per developer per epic; use story IDs in commits. Rebase only your own branch on the merged default; never force push shared branches. Merge A first when the new endpoints are additive and tested; B uses fixtures until A merges, then rebase and switch real adapter. For E01 B can merge first if shell is isolated; A owns mounting. If both need a shared file, A makes a small standalone contract/wiring commit and B waits only for that interface, not the feature. Resolve overlaps before coding; no concurrent edits to README, contracts, CI or migrations. Keep default branch deployable; use feature flag KN1GHTS_ENABLED=false until supported. B must not change authorization via frontend. A must not reformat B's templates.

## Merge authority (binding)

Developer A (KuantumKnight) may open and merge A-owned PRs without Developer B approval once required CI passes, acceptance criteria are verified, the diff is self-reviewed, and the current base is integrated. Developer B (AyuMans) requires Developer A approval and passing CI before merging B-owned PRs. No direct pushes to locked-platform, force pushes, or bypass of required checks. The approval exception is only for Developer A; enforce it with separate GitHub approval and CI rules where available. For changes affecting scoring, authorization, private delivery, runner isolation or migrations, run relevant production-like integration tests before merging. Both developers still verify the combined epic before starting the next.

## Definition of done for each epic

All five assigned stories accepted; demo against fresh checkout; A self-review and B review by A under the merge authority above; unit and integration assertions linked in PR; error, loading, empty and permission-denied states handled; no browser console errors; mobile keyboard path works. A runs relevant Locked regression and server tests; B runs UI checks using synthetic fixtures and real adapter. Do not merge code that leaks future content, bypasses eligibility, doubles scores or breaks native CTFd. Security is part of every feature, not a gate postponed until E11. E11 verifies the integrated result; cannot promise absence of unknown vulnerabilities. Keep a rollback path. Each epic has five stories, not five documents.

## Owner decisions

A/B labels are roles, not named assignments. Both verify the integrated epic; A may self-merge A-owned changes as specified above. Event end, wave release times, scoring model, retention/appeal deadline, infrastructure capacity and actual challenge content still require organizer decisions; keep them configurable. No invented release schedule. Event starts 2026-12-27 09:00 IST (03:30 UTC). No live production enablement without those decisions and rehearsal.
