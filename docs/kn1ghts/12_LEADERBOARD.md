# Leaderboard and wanted board

## Rank and visibility

Use the configured CTFd scoring identity and authoritative score. Define and publish tie-break rules before launch. A proposed rule for fixed scoring is score descending, earliest attainment of final score, then stable internal ID for pagination. Confirm equivalent semantics with the configured scoring mode before implementation. Exclude hidden and disqualified identities according to the approved event policy.

## Freeze and finalization

Record a server-generated public snapshot at the freeze boundary based on accepted scoring events. During freeze, display snapshot time and serve consistent rows and pagination from that revision. Authorized staff retain access to live scores. Unfreeze or final publication requires a verified snapshot and an audited staff action.

## Wanted board

Render the same standings within the immersive interface with accessible text, safe display names, clear ranking and optional approved visuals. Expose only public identity labels and event-approved stats. Show refresh time and gracefully handle stale data.

## Tests

Use fixtures for ties, concurrent solves, penalties, freeze boundaries, pagination, cancellations and finalization. Compare both views and validate score totals against the system of record before final standings go live.
