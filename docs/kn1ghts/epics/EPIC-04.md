# EPIC-04 · Anti-cheat and Fair Play

- **Proposed status** Backlog
- **Dependencies** EPIC-01, EPIC-03

## Outcome

Give event staff a privacy-conscious workflow for integrity review, proportionate rate controls and auditable enforcement.

## Specifications

[Threat Model](../03_THREAT_MODEL.md) · [Challenge Progression](../06_CHALLENGE_PROGRESSION.md) · [Leaderboard](../12_LEADERBOARD.md) · [Fair Play](../13_FAIR_PLAY.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Security Testing](../17_SECURITY_TESTING.md) · [Event Runbook](../19_EVENT_RUNBOOK.md)

## Implementation issues

### EPIC-04-01

Publish rules and define evidence fields, access, retention, handling of shared-network participants and contest appeals.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-04-02

Add rate enforcement around supported actions plus correlation IDs and sanitized activity events.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-04-03

Build investigator case review with evidence, severity, reviewer, rule citation, status and outcome. Add a separate approval step for sanctions under the proposed policy.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-04-04

Integrate reversible score consequences with CTFd and reconcile live and frozen standings according to approved rules.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Rehearse a candidate alert, a false positive, an approved adjustment and an appeal. Confirm score updates, staff permissions and audit evidence.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Use several teams sharing a network and verify legitimate activity does not create automatic sanctions.
- [ ] Verify that case evidence and exports are restricted to the assigned staff roles and redact submitted flag data.
- [ ] Run an appeal reversal and compare sanction history, live standings and frozen public projection.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.

## Reuse existing review and restriction mechanisms

Trace the [Locked operator workflow](../../LOCKED.md) and the existing [Fair Play tests](../../../tests/locked/test_fair_play.py) before adding event-specific controls. Implement additions through existing incident, restriction, decision and appeal paths where they preserve behavior. Verify temporary restriction expiry and explicit staff release, as well as reviewed public decisions and appeal handling.
