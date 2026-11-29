# EPIC-07 · Detective room and navigation

- **Proposed status** Backlog
- **Dependencies** EPIC-05, EPIC-06

## Outcome

Turn the detective room into an accessible navigation surface with robust fallback behavior.

## Specifications

[Interface Design](../08_INTERFACE_DESIGN.md) · [Detective Room](../09_DETECTIVE_ROOM.md) · [Spy Phone](../11_SPY_PHONE.md) · [Leaderboard](../12_LEADERBOARD.md) · [Asset Manifest](../15_ASSET_MANIFEST.md)

## Implementation issues

### EPIC-07-01

Design scene regions and pair each with canonical destination, semantic label and focus behavior.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-07-02

Implement mission desk, wanted board, spy phone and settings entrances, with direct links and browser history support.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-07-03

Connect unread counts and navigation state through projected data. Add art/audio degradation and mobile layout.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-07-04

Run keyboard and screen-reader checks for overlay focus, back behavior, zoom and reduced-motion transitions.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Every destination is reachable from the room, with text navigation available even when media fails. Verify correct state after session refresh.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Complete a keyboard-only tour of every destination and verify overlay dismissal restores the expected focus.
- [ ] Disable individual scene assets and verify equivalent navigation and unread announcements remain reachable.
- [ ] Test direct destination links on narrow viewports and browser Back from each overlay.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
