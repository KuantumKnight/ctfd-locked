# EPIC-09 standings and Fair Play backend

## Standings

The KN1GHTS endpoints use the existing JSON envelope and CTFd session. Send the session's `CSRF-Token` header for JSON mutations. Public standings honor native account and score visibility. GET `/api/v1/kn1ghts/standings?limit=25&cursor=...` returns, for example:

```json
{
  "success": true,
  "data": {
    "items": [{ "rank": 1, "name": "Training Team", "score": 100 }],
    "next_cursor": null,
    "snapshot_at": "2026-12-27T07:00:00Z",
    "frozen": true,
    "state": "frozen",
    "version": 1
  }
}
```

Use `next_cursor` unchanged. The limit is 1–50. A changed list returns HTTP 409 `stale_cursor`. Discard the previous page and refresh. Scores use native CTFd solves and awards. Ties use the native earliest scoring timestamp and scoring row ID, with account ID as the stable last tie-breaker. Hidden, banned, and adjudicated disqualified teams are omitted from public rankings. The native scoreboard and directory derive ranks from the same projection.

Configure the existing CTFd freeze timestamp before it takes effect. At the boundary, the worker captures a snapshot from scoring events strictly before that timestamp. The read path catches up if the worker is unavailable. Values for stock dynamic challenges use the native decay formula with the cutoff solve count. If the worker is unavailable at the boundary, backfill can only use retained score rows, challenge settings, and identity visibility. Reviewed Fair Play corrections and visibility changes remain effective during freeze and can invalidate a pagination cursor.

GET `/api/v1/kn1ghts/staff/standings` requires an active CTFd administrator and returns live standings with the same row shape and current publication state/version. POST `/api/v1/kn1ghts/staff/standings/command` takes `{"action":"unfreeze","expected_version":1,"reason":"Verified the event standings."}`. The action can also be `finalize`, which captures a new official snapshot from current scoring activity. Operations require an existing snapshot and record actor, reason, and version. The state becomes `released` or `final`. After the cutoff, use this workflow for public standings transitions.

## Wanted and appeals

GET `/api/v1/kn1ghts/wanted?limit=25&cursor=...` returns HTTP 200 with `{"success":true,"data":{"items":[...],"next_cursor":null}}`. The limit is 1–50. Pass the opaque `next_cursor` to fetch the next page. The cursor is null on the last page and a changed list returns HTTP 409 `stale_cursor`. Each item contains exactly these fields:

```json
{
  "id": 41,
  "team": "Training Team",
  "status": "upheld",
  "appeal_status": "under_appeal",
  "disqualified": true,
  "summary": "Reviewed competition rules decision."
}
```

Status is `published`, `upheld`, or `overturned`. Appeal status is `none`, `under_appeal`, `upheld`, or `overturned`. `disqualified` is a required JSON boolean. It is true only when this public case has a currently effective disqualification approved by a reviewer other than the proposer. It is false for points penalties, temporary submission restrictions, reviewed disclosures without a sanction, overturned or reversed disqualifications, and any case without an effective reviewed disqualification. A pending appeal leaves the boolean true while the disqualification remains active. It becomes false when an approved reversal reinstates the team. Public readers receive only reviewed disclosures and generic correction text for overturned outcomes. Public summaries withhold private labels. Use GET `/api/v1/locked/records/mine` to display the signed-in team's own appeal eligibility, then POST `/api/v1/locked/records/{id}/appeal` with `{"statement":"Synthetic appeal details."}`. Keep the existing Locked authentication, CSRF, and strict team ownership. A pending or already-resolved case can only have one appeal. Public disclosures and new appeals expire at the configured Locked retention boundary. Review and reversal are audited using Locked events.

## Staff review

Use the existing Locked incident and decision admin routes. After confirming an incident, POST `/api/v1/locked/admin/incidents/{id}/decision` with the existing `rule`, `summary` and `penalty` fields and optional `"sanction":{"kind":"points","points":25}`. Omit the sanction or use `{"kind":"none"}` for a disclosure without a score change. `{"kind":"disqualify"}` excludes the team from scoring and public ranking while preserving team access for appeal. Existing temporary submission restrictions retain their own lifecycle.

PATCH `/api/v1/locked/admin/decisions/{id}` with `{"action":"publish"}` requires an administrator other than the proposer. Reviewed publication text is immutable. For legacy decisions, `action:"propose"` plus the optional sanction records a proposal for a fresh second review. An appeal affecting an active sanction needs `{"action":"propose_overturn","resolution":"Synthetic review found a false positive."}` followed by `{"action":"overturn"}` from a different administrator. Uphold requires a pending appeal, a private `resolution`, and a reviewer other than the original proposer. A points reversal removes its specific native award and retains the original adjustment and reversal in the private audit trail. Accepted solves stay authoritative throughout.
