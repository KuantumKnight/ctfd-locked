# Wave and redaction

## Lifecycle and clock

Use draft → scheduled → published, with explicit withdrawal after publication. An authorized staff member may cancel a schedule before publication. Store schedule timestamps in UTC and display in the event timezone. A schedule alone never publishes data. At or after the due instant, a durable job validates and atomically publishes the wave. Publish retries reuse the same command key and produce a single authoritative transition.

## Projection rules

An unknown wave exposes nothing. A discoverable scheduled wave exposes only approved teaser text and public availability timing when configured. Published waves expose material through the mission and stage entitlement checks. Withdrawal stops new delivery immediately and bumps the read revision. Staff should treat previously downloaded files as irretrievable from participant devices.

## Redaction handling

Build the preview DTO from an explicit field allowlist. Exclude actual text, counts that reveal puzzle structure, private asset names, connection details, disabled download URLs and future story branches. Apply the same policy to search, embeds, announcements, HTML metadata and assets.

## Failures and verification

If publication fails, retain the previous public revision and raise a job failure for staff to inspect. A staging rehearsal must cover before, at and after the boundary, duplicate jobs, withdrawal and expiry of privately delivered assets. Record schedule lag and publication actor in the release log.
