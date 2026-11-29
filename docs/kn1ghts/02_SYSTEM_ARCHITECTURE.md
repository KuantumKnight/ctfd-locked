# System architecture

## Baseline audit

Pin the upstream CTFd revision and document plugin/theme boundaries, auth hooks, scoring behavior, download delivery, route registration, database engine and deployment manifests. Compare fork changes with upstream, and trace list, detail, solve, score and download flows using synthetic content. Record file paths and commit hashes in EPIC-01.

## Service boundaries

Reuse CTFd identity, sessions and scoring where the audit supports them. Add mission catalog, versioned release policy, entitlement evaluation and read projections at a tested extension boundary. Both interfaces consume the same projections. Private asset delivery must depend on the same entitlement decision. Release scheduling and announcements use durable jobs with unique command keys.

## Proposed persistence

Store mission and wave definitions with immutable revision IDs, ordered stage membership, schedule and publication timestamps, and a unique relationship from each stage to its backing challenge within a revision. Persist acknowledgments by user and rules version, announcements by revision and audience, and staff events by unique event ID. Protect accepted solves with a scoring identity/challenge uniqueness guarantee at the authoritative writer. Keep audit events append-only for application roles.

## Command ordering and failure

Resolve identity and resource under the transaction used to confirm eligibility. Serialize acceptance against relevant state transitions or use version checks with bounded retry. Commit authoritative state before emitting derived notifications. Where a single transaction cannot cover integration effects, record a durable outbox event and replay it with a consumer deduplication key. Cache keys must account for audience and revision or use private bypass.

## Observability and maintenance

Trace command IDs across request, job and projection logs. Alert on release job lag, validation failure, score reconciliation mismatches and elevated authorization errors. Keep integration points inventoried so a CTFd upgrade can rerun the same contract suite.

## Current integration points

| Verified repository location                         | Integration responsibility                                                                                                                                                          |
| ---------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Locked routes](../../CTFd/plugins/locked/routes.py) | Inventory artifact creation and download, instance lifecycle, tickets, gateway authorization, and Fair Play operations before introducing mission gating.                           |
| [Locked models](../../CTFd/plugins/locked/models.py) | Preserve existing assignment, revision, incident and decision semantics. Associate a new mission stage with the backing challenge without duplicating its flag or assignment state. |
| [Locked regression suite](../../tests/locked)        | Extend relevant competition, operations and Fair Play scenarios with synthetic mission fixtures.                                                                                    |
| [Locked deployment guide](../LOCKED.md)              | Preserve separation between platform and runner, with MariaDB for production row locking and Redis for upstream attempt accounting.                                                 |
