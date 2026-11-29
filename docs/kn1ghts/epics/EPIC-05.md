# EPIC-05 · Dual interface architecture

- **Proposed status** Backlog
- **Dependencies** EPIC-01

## Outcome

Provide immersive and compact modes with equivalent event functions driven by approved shared projections.

## Specifications

[System Architecture](../02_SYSTEM_ARCHITECTURE.md) · [Interface Design](../08_INTERFACE_DESIGN.md) · [Detective Room](../09_DETECTIVE_ROOM.md) · [Visual Novel](../10_VISUAL_NOVEL.md) · [Spy Phone](../11_SPY_PHONE.md) · [Leaderboard](../12_LEADERBOARD.md)

## Implementation issues

### EPIC-05-01

Define the shared route map, capability adapters, global settings and error/status components.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-05-02

Build compact navigation and an immersive shell that can render the same mission, attempt, phone and standings components.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-05-03

Persist preference, map deep links, recover route after session refresh, and support reduced motion, keyboard use and responsive layout.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-05-04

Build component acceptance fixtures for locked, empty, loading, expired and recoverable error states.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Complete a synthetic event in both modes. Switching preserves current route and progress and fallback survives optional scene/media failure.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Compare route and action parity in both modes using onboarding, an accepted solve, a phone message and the standings.
- [ ] Test viewport changes and keyboard focus recovery when switching mode with an open dossier.
- [ ] Simulate lost connection at submit time and confirm both interfaces reconcile before retrying.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
