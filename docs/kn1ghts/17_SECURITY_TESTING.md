# Security testing

## Test setup

Use isolated staging and synthetic flags, users, scores, teams and assets. Establish a known baseline for event window, membership, revision, wave and current stage. Exercise supported web and API routes using authorized test identities. Inspect response projections and compare accepted state and audit results before and after each test.

## Regression matrix

| ID     | Fixture                                   | Required assertion                                                  |
| ------ | ----------------------------------------- | ------------------------------------------------------------------- |
| SEC-01 | Anonymous and revoked sessions            | Protected resources remain unavailable                              |
| SEC-02 | Two separate teams                        | Team-only data and attempts stay scoped                             |
| SEC-03 | Scheduled unreleased wave                 | HTML, data and assets carry only approved teaser fields             |
| SEC-04 | Published mission with locked successor   | Successor content and solve mutations remain unavailable            |
| SEC-05 | Parallel accepted requests from teammates | One solve contribution and stable next eligibility                  |
| SEC-06 | Withdrawal during active requests         | Ordered result and expired entitlement according to delivery policy |
| SEC-07 | Staff roles across all actions            | Only authorized roles mutate state, each mutation audited           |
| SEC-08 | Cache and refresh across identities       | No projection reuse between incompatible audiences                  |
| SEC-09 | Content renderer sanitization fixtures    | Only approved elements and URLs are rendered                        |
| SEC-10 | Backup and restore                        | Reconciled scores, revisions, scheduling and roles after recovery   |

## Evidence and release gate

Capture sanitized response fields, state transitions, revision IDs and test run metadata. Each failed security invariant blocks release until reviewed and re-tested. Add route coverage when CTFd, plugins, storage, themes or edge rules change.
