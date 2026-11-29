# Threat model

## Assets and boundaries

Protect credentials, sessions, unreleased challenge material, scoring integrity, private team activity and Fair Play evidence. Boundaries include browser to application, application to CTFd, staff console to privileged commands, object storage to participant and public leaderboard projection to scoring records.

## Threat register

| Scenario                                | Impact                              | Required control                              | Evidence                                  |
| --------------------------------------- | ----------------------------------- | --------------------------------------------- | ----------------------------------------- |
| Entitlements differ between surfaces    | Premature access                    | Shared authorization plus response projection | Persona/resource response matrix          |
| Edge caches reuse private responses     | Cross-team disclosure               | Private caching policy and audience isolation | Staging cache tests using synthetic teams |
| Concurrent retries overlap publication  | Inconsistent score or visibility    | Atomic commands and uniqueness                | Concurrency tests and reconciliation      |
| Staff privileges are misassigned        | Unauthorized release or adjustment  | Explicit role grants and action checks        | Role matrix and audit exports             |
| Authored content contains unsafe markup | Browser executes unintended content | Renderer allowlist and safe URL policy        | Sanitizer fixtures and rendering checks   |
| Abuse signals produce false positives   | Unfair penalties                    | Human review and appeal workflow              | Synthetic case rehearsal                  |

## Incident posture

Contain exposure by pausing the affected surface or revision. Record incident timing in UTC, preserve sanitized evidence, measure the affected audience, and assign a recovery lead. Avoid placing flags, secrets or private participant records into issue trackers. Re-evaluate risks after route, asset, identity, deployment and scoring changes.
