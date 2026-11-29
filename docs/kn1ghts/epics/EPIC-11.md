# EPIC-11 · Author customization and outro

- **Proposed status** Backlog
- **Dependencies** EPIC-02, EPIC-05, EPIC-08

## Outcome

Enable reviewed event content packages, narrative checkpoints and a completion-gated outro.

## Specifications

[Mission System](../04_MISSION_SYSTEM.md) · [Interface Design](../08_INTERFACE_DESIGN.md) · [Visual Novel](../10_VISUAL_NOVEL.md) · [Author Guidelines](../14_AUTHOR_GUIDELINES.md) · [Asset Manifest](../15_ASSET_MANIFEST.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Master Checklist](../20_MASTER_CHECKLIST.md)

## Implementation issues

### EPIC-11-01

Define author-facing content schema, manifest validation and preview workflow with explicit assets and localization fallbacks.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-11-02

Implement visual novel scene rendering, optional branches, transcript, skip and saved checkpoints with revision migration rules.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-11-03

Gate outro content by the shared completion and publication policy. Provide a compact completion summary and safe fallback when the scene is missing.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-11-04

Rehearse a complete author submission, review, approval and staged publication with sample content and inaccessible-resource fixtures.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] A reviewer can create and preview a valid package, reject missing or restricted references, and observe the outro only once the player is eligible.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Validate a content package with a missing asset, an unreachable exit and a scene gated by a future wave.
- [ ] Resume a scene checkpoint across an approved revision mapping and exercise the fallback when mapping is absent.
- [ ] Verify that the eligible player can skip to a readable completion summary without changing solve state.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
