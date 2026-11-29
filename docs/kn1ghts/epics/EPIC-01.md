# EPIC-01 · Repository audit and foundation

- **Proposed status** Backlog
- **Dependencies** None

## Outcome

Establish a repeatable CTFd baseline and select supported extension boundaries before introducing event behavior.

## Specifications

[Master Specification](../00_MASTER_SPECIFICATION.md) · [Non Negotiable Rules](../01_NON_NEGOTIABLE_RULES.md) · [System Architecture](../02_SYSTEM_ARCHITECTURE.md) · [Threat Model](../03_THREAT_MODEL.md) · [Security Testing](../17_SECURITY_TESTING.md) · [Deployment](../18_DEPLOYMENT.md)

## Implementation issues

### EPIC-01-01

Inventory the checkout, upstream revision, fork changes and build inputs. Record a path and reviewer for each extension point.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-01-02

Trace authentication, challenge listing, details, resource delivery, score writes, leaderboard, admin actions and scheduled jobs from entry point to persistence.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-01-03

Run the baseline locally with synthetic data and record setup, current test results and known failures with exact commands.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-01-04

Write an architecture decision for plugin/theme boundaries, database transaction support, scoring identity and private file delivery. Make migration and rollback assumptions explicit.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Deliver a route and scoring writer inventory, a reproducible baseline and a staging promotion checklist. A reviewer can connect each proposed control to a verified extension point.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Baseline builds in a fresh checkout with seed data; a reviewer can reproduce it from the pinned revision.
- [ ] Route catalog records owner, authorization point, read or write behavior, native counterpart and evidence for each surface.
- [ ] Compare existing plugin behavior and supported database constraints before choosing the migration and transaction path.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.

## Audit starting points

Start with the verified baseline in the [master specification](../00_MASTER_SPECIFICATION.md) and the integration table in [system architecture](../02_SYSTEM_ARCHITECTURE.md). Record route, actor, existing authorization function, new wave/stage policy location and regression fixture for each candidate integration. Keep public standings and the Fair Play Record in the inventory alongside private artifacts and instance grants.
