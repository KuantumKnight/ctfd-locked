# EPIC-02 · Secure mission and wave system

- **Proposed status** Backlog
- **Dependencies** EPIC-01

## Outcome

Create immutable mission revisions and atomic wave publication with field-level redaction and controlled resource delivery.

## Specifications

[System Architecture](../02_SYSTEM_ARCHITECTURE.md) · [Threat Model](../03_THREAT_MODEL.md) · [Mission System](../04_MISSION_SYSTEM.md) · [Wave And Redaction](../05_WAVE_AND_REDACTION.md) · [Asset Manifest](../15_ASSET_MANIFEST.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Security Testing](../17_SECURITY_TESTING.md)

## Implementation issues

### EPIC-02-01

Implement mission, wave, stage membership and revision persistence. Validate uniqueness, ordering, references and edit impact before publication.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-02-02

Implement staff draft, preview, schedule, publish, cancel and withdraw commands with record versions and audit events.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-02-03

Define absent, teaser and released response schemas. Apply them to list, detail, search, embedded and asset surfaces through shared policy.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-02-04

Connect scheduler, private storage and revision invalidation. Document retry behavior, replay audit and expected revocation delay.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Prove that two concurrent publishing jobs produce one transition, rehearsal fixtures reveal only approved fields before release, and a failed revision leaves the previous valid one active.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Create a future discoverable wave with a synthetic private file; assert the exact teaser field set and no asset metadata.
- [ ] Replay the same scheduled command across two workers and confirm one state transition, one audit entry and the same published revision.
- [ ] Stage withdrawal during an active player session and measure expiry of delegated asset access against the event policy.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
