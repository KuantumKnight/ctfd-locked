# EPIC-08 · Mission dossiers

- **Proposed status** Backlog
- **Dependencies** EPIC-02, EPIC-03, EPIC-05

## Outcome

Present versioned mission briefs, player-safe status and protected handouts in both interfaces.

## Specifications

[Mission System](../04_MISSION_SYSTEM.md) · [Wave And Redaction](../05_WAVE_AND_REDACTION.md) · [Challenge Progression](../06_CHALLENGE_PROGRESSION.md) · [Interface Design](../08_INTERFACE_DESIGN.md) · [Author Guidelines](../14_AUTHOR_GUIDELINES.md) · [Asset Manifest](../15_ASSET_MANIFEST.md)

## Implementation issues

### EPIC-08-01

Define dossier sections, release prerequisites, completion text, deep links and allowlisted content formats.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-08-02

Build a dossier projection that resolves each eligible section and attachment under the active mission revision.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-08-03

Render teaser, available, in-progress, completed, withdrawn and media failure states. Keep links and stage status consistent across interfaces.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-08-04

Design an author preview matrix with old revision, early release, partial completion and withdrawn fixtures.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Verify the same dossier visibility and attachment access in each mode and confirm completed progress survives a compatible revision change.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Use a dossier containing public teaser, wave-bound text and stage-bound handouts. Compare projections at all three visibility levels.
- [ ] Verify old deep links resolve under a compatible published revision and missing or withdrawn sections degrade to safe text.
- [ ] Test the reviewer workflow with synthetic attachments to show no participant score or read state changes.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
