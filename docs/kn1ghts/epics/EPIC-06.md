# EPIC-06 · Authentication and onboarding

- **Proposed status** Backlog
- **Dependencies** EPIC-01

## Outcome

Support an authenticated, resumable entry flow tied to the correct event scoring identity.

## Specifications

[Non Negotiable Rules](../01_NON_NEGOTIABLE_RULES.md) · [System Architecture](../02_SYSTEM_ARCHITECTURE.md) · [Authentication Onboarding](../07_AUTHENTICATION_ONBOARDING.md) · [Interface Design](../08_INTERFACE_DESIGN.md) · [Admin Guide](../16_ADMIN_GUIDE.md) · [Security Testing](../17_SECURITY_TESTING.md)

## Implementation issues

### EPIC-06-01

Verify supported login, registration and recovery flows. Document team and invite configuration, cookies, session invalidation and staff role enforcement.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-06-02

Implement rule acknowledgment by revision and guided team or individual setup. Define when a changed rule requires acknowledgment again.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-06-03

Persist onboarding milestones and mode preference. Implement safe redirects and session-expiration recovery for deeply linked content.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

### EPIC-06-04

Check registration closure, late invitations, account changes and interrupted onboarding against the event policy.

- [ ] Implement and review the scoped deliverable.
- [ ] Attach the relevant verification output to the tracking issue.

## Acceptance criteria

- [ ] Verify that authentication gets the correct participant to the intended route and each transition produces the correct protected access.

- [ ] Close tracked dependencies and attach the applicable verification results.
- [ ] Record relevant implementation decisions and operator-facing changes.

## Verification scenarios

- [ ] Start onboarding with one rules revision, interrupt the flow, then resume after a new revision is published.
- [ ] Verify an expired session or revoked team membership returns the correct sign-in or membership state before serving protected data.
- [ ] Check unauthorized return targets are rejected and valid local deep links resume.

## Review handoff

Assign the epic to a lead when it moves to Ready. Link implementation pull requests and all issues created from the task IDs above. Record staged verification against the referenced specifications before marking this epic Done.
