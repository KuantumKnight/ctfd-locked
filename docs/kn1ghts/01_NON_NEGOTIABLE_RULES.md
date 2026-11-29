# Non-negotiable rules

## Authorization invariants

Authorize each view, list, mutation and resource fetch for the current authenticated principal, scoring identity, active content revision and release state. Use one decision service with explicit deny on missing state or failed eligibility evaluation. Player UI visibility never grants permission.

## Publication and progression

Future wave payloads, flags, internal identifiers and solution material remain outside player responses and public assets. Redacted views contain an independently authored allowlist of public fields. A successful solve may unlock only the next eligible challenge. Two concurrent accepted requests must produce one solve contribution per scoring identity and challenge.

## Equity and staff access

Both interfaces expose the same rules and participant actions. Animation, audio, story choices and clues in decorative navigation must have accessible equivalents. Staff powers are role-scoped. Publish, revoke, score adjustments and override decisions require auditable context. Staff preview stays separate from player state and scoring.

## Stop-ship conditions

Block promotion when an unauthorized principal can receive protected content or alter progress, when unreleased data enters a build or cache, when retries can double score, or when operators cannot recover from a failed release. Document remediation, rerun affected checks and attach evidence before closing the gate.
