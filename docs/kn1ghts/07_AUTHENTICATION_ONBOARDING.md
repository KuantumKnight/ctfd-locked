# Authentication and onboarding

## Account lifecycle

Use the supported CTFd session and account flows verified in EPIC-01. Configure public registration, invite-only registration or staff provisioning per event. Define email verification, recovery, team size, membership lock and staff MFA using the supported deployment identity options. Reauthorize membership on each protected request.

## Onboarding state

After session establishment, guide the user through the event rules revision, team or individual setup and interface preference. Represent onboarding as resumable server state where it gates event access. Persist acknowledgment by user, rules revision and timestamp. Include a plain explanation of how and when changes to rules require re-acknowledgment.

## Session and redirects

Use secure cookies and framework request protections, rotate sessions on authentication changes, and restrict return destinations to approved local routes. Offer accessible error and recovery UI, and prevent account existence disclosure in public recovery messaging.

## Edge cases

Verify expired and revoked sessions, interrupted onboarding, new rules revisions, team membership changes, invited late participants and registration closure. Onboarding completion cannot release resources outside wave and progression policy.
