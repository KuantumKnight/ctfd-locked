# Challenge progression

## Eligibility

Resolve the scoring identity from the session. A stage is playable when the event allows attempts, the account and membership are eligible, the wave is published, the stage is active and all earlier required stages are accepted. A previously accepted stage may be readable according to the event policy. Restricted stages expose only explicitly approved status copy.

## Submission contract

Validate the request shape, membership, event window, stage eligibility and rate policy before checking the flag. Use CTFd's approved flag verification path. Persist the authoritative acceptance with a database uniqueness guarantee. Return stable already-accepted semantics for duplicate submissions. Record activity without retaining submitted flags in logs or analytics.

## Concurrency and legacy paths

Protect native CTFd routes and all integration surfaces with the same rules. Preserve CTFd scoring modes chosen during the audit. Ensure publication, withdrawal and solve acceptance have a defined ordering. Score projections may lag briefly after commit. The challenge view can refresh from the authoritative progression state.

## Verification

Cover first stage eligibility, direct access to future stages, cross-team membership changes, event boundary, simultaneous correct submissions and late retries. Assert no mutation on denial, stable score on duplicate acceptance and the expected next stage only.

## Locked challenge integration

Apply the mission decision to authorization for personalized artifact requests, downloads, instance actions and gateway grants as well as the CTFd attempt path. Preserve existing team assignment and active challenge revision checks. Define how a wave withdrawal affects an already issued grant or running instance, then verify revocation and cleanup through the existing lifecycle. Keep staff and service authentication at the respective trust boundaries.
