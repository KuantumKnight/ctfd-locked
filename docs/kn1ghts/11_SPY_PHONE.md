# Spy phone and announcements

## Message model

Define an announcement revision with ID, title, sanitized body, severity, audience, publication time, optional expiry and optional deep link. Supported audiences include all eligible participants, a configured group or a specific scoring identity. Per-user read state uses announcement revision and timestamp. Define whether edits reset read status by publishing a new revision.

## Delivery

Render an authorized inbox and unread count from the same filter. Stable cursor ordering uses publication time and ID. Unread marking is idempotent. Polling or push carries only data the session is entitled to receive and stops on expiry. Reload the authoritative projection on reconnect. External notification channels require a separate event decision.

## Staff workflow

Preview as the intended audience, validate deep links against visibility, schedule or publish, verify delivery and correct via a superseding revision. Withdrawal removes the message from subsequent inbox views. Attach the announcement ID to operational incident records.

## Integrity tests

Verify team isolation, drafts and future announcements being absent, read persistence across interfaces, repeated mark-read commands and inbox behavior after membership changes. An urgent message remains accessible as text without sound or animation.
