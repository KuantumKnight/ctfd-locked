# EPIC-03 · Sequential challenge authorization

- **Proposed status** Backlog
- **Dependencies** EPIC-01, EPIC-02

## Outcome

Keep every player challenge operation consistent with mission order, wave and scoring identity.

## Specifications

[Non Negotiable Rules](../01_NON_NEGOTIABLE_RULES.md) · [System Architecture](../02_SYSTEM_ARCHITECTURE.md) · [Challenge Progression](../06_CHALLENGE_PROGRESSION.md) · [Security Testing](../17_SECURITY_TESTING.md)

## Implementation issues

### EPIC-03-01

Build a single stage eligibility decision shared by native CTFd routes and both player modes. Specify stable reason codes and player-safe messages.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-03-02

Integrate CTFd flag verification with an accepted-solve write that handles duplicate requests and preserves the authorized scoring mode.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-03-03

Gate hints, downloads, attempts and challenge metadata. Test events opening and closing, withdrawal and team membership changes.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-03-04

Add scoring and progression reconciliation and document how rejected requests and database conflicts are surfaced.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Demonstrate one scoring contribution under concurrent team submissions and zero mutations from early, expired or out-of-scope attempts.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] For a released mission with stages A and B, verify B is inaccessible at the start, available after A commits, and unaffected by A retries.
- [ ] Verify that the list, detail, resource and submission handlers use the same entitlement result for revoked membership.
- [ ] Reconcile individual and team-mode fixtures with native scoring and document the verified supported modes.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
