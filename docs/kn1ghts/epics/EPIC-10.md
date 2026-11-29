# EPIC-10 · Leaderboard and wanted board

- **Proposed status** Backlog
- **Dependencies** EPIC-03, EPIC-04, EPIC-05

## Outcome

Present reproducible standings using authoritative CTFd scores and a consistent freeze policy.

## Specifications

[Interface Design](../08_INTERFACE_DESIGN.md) · [Leaderboard](../12_LEADERBOARD.md) · [Fair Play](../13_FAIR_PLAY.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Event Runbook](../19_EVENT_RUNBOOK.md)

## Implementation issues

### EPIC-10-01

Confirm event score mode, tie-breaks, team naming rules, disqualification behavior and publication policy.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-10-02

Build a revisioned public scoreboard projection and staff-live view. Support consistent paging across a freeze.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-10-03

Implement accessible compact standings and immersive wanted board using a shared rank payload.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-10-04

Add freeze, reconciliation and approval commands with evidence for finalization and recovery.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Demonstrate identical rankings across modes for ties, penalties, freezes and final publication. Confirm staff-live visibility is role-scoped.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Use fixtures with equal scores, changes across the freeze boundary and hidden teams. Validate rank and pagination consistency.
- [ ] Apply a staff adjustment during freeze and compare public snapshot with staff-live projection.
- [ ] Reconcile the candidate final board against authoritative results before publishing it.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
