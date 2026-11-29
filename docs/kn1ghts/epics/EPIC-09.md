# EPIC-09 · Spy phone and announcements

- **Proposed status** Backlog
- **Dependencies** EPIC-02, EPIC-05, EPIC-06

## Outcome

Deliver authorized staff messages with durable per-user read state and accessible participant feedback.

## Specifications

[Interface Design](../08_INTERFACE_DESIGN.md) · [Spy Phone](../11_SPY_PHONE.md) · [Fair Play](../13_FAIR_PLAY.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Event Runbook](../19_EVENT_RUNBOOK.md)

## Implementation issues

### EPIC-09-01

Specify audience resolution, versioning, expiry, deep-link policy and unread calculation.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-09-02

Build staff preview, schedule, publish, supersede and withdraw operations with audit and command deduplication.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-09-03

Build inbox ordering, cursor, read writes and reconnect behavior. Keep all delivery paths within the same audience filter.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-09-04

Test team changes, expired sessions, reconnection, urgent announcements, link visibility and repeat read operations.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Verify a scheduled release produces one message, unread state matches both modes and unrelated teams do not receive private content.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Schedule an urgent team message, then verify audience scope and unread count in both modes before and after publication.
- [ ] Submit repeated read acknowledgments and confirm read state is unchanged by retries.
- [ ] Change membership and verify the old team's items and unread counts no longer appear after refresh.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
