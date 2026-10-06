# Locked contracts, version 1

These contracts are for the pinned CTFd 3.8.8 plugin and the separately installed Linux runner. Participant routes use CTFd session authentication plus `CSRF-Token` for mutations, or a personal API token. Service routes require `X-Locked-Service-Token` behind private TLS ingress. Runner management routes require `Authorization: Bearer <service token>` behind private TLS ingress.

## Participant and public APIs

All paths below are relative to `/api/v1/locked`. Success responses are `{ "success": true, "data": ... }`; plugin errors include an HTTP error status and `{ "success": false, "error": ... }`. Resource IDs confer no authority: ownership, current team membership, challenge availability, and revision are checked server-side.

| Method     | Path                        | Result                                                                          |
| ---------- | --------------------------- | ------------------------------------------------------------------------------- |
| GET        | `/restriction`              | `restricted`, UTC `until` or null                                               |
| GET / POST | `/challenges/{id}/artifact` | Status, safe error and own-team download path; POST requests/retries generation |
| GET        | `/artifacts/{id}/download`  | Completed private file only                                                     |
| GET / POST | `/challenges/{id}/instance` | Status, ID, generation, UTC lease expiry; POST starts idempotently              |
| POST       | `/instances/{id}/extend`    | Renew lease from now for 30 minutes                                             |
| POST       | `/instances/{id}/reset`     | New instance generation, same assignment seed/flag                              |
| POST       | `/instances/{id}/stop`      | Revoke grants and enqueue stop                                                  |
| POST       | `/instances/{id}/ticket`    | Single-use two-minute ticket and authenticated gateway origin; never the flag   |
| GET        | `/records`                  | Public, sanitized, visibility-sensitive decisions                               |
| GET        | `/records/mine`             | Own team's published decisions                                                  |
| POST       | `/records/{id}/appeal`      | Private `statement` (1–5000 characters), one appeal per own published decision  |

Submit flags through CTFd's existing `/api/v1/challenges/attempt` endpoint. Restrictions return HTTP 423, a generic review/contact message and UTC expiry before upstream attempt accounting. Foreign flags otherwise receive the normal incorrect response.

## Administration

Every `/admin/*` route requires a CTFd administrator. Timeline export uses bounded, redacted event data. Decision actions never imply score adjustments or bans.

| Method      | Path                              | Parameters / behavior                                                                                |
| ----------- | --------------------------------- | ---------------------------------------------------------------------------------------------------- |
| GET         | `/admin/summary`                  | Open incident count for live badge                                                                   |
| GET         | `/admin/incidents`                | Optional `team_id`, `status`, `offset`, `limit` (max 200)                                            |
| PATCH       | `/admin/incidents/{id}`           | Private `notes`, review `status`; reopening a confirmed incident unpublishes its decision            |
| GET         | `/admin/timeline`                 | Optional `team_id`, `challenge_id`, comma-separated `ids`; max 200 events                            |
| POST        | `/admin/incidents/{id}/decision`  | Confirmed team violation only; required public `rule`, `summary`, `penalty`; initially private       |
| GET         | `/admin/decisions`                | Private decision/appeal queue                                                                        |
| PATCH       | `/admin/decisions/{id}`           | `action`: edit, publish, unpublish, uphold, overturn; appeal resolution required for uphold/overturn |
| POST        | `/admin/teams/{id}/release`       | Fresh restriction counting boundary, audited release                                                 |
| POST        | `/admin/challenges/{id}/revision` | Explicit `confirm: true`, approved `manifest`; stops old instances and revokes grants                |
| GET / PATCH | `/admin/settings`                 | Retention, timing thresholds, encrypted webhook destination and format                               |
| POST        | `/admin/webhook/test`             | Enqueue a test, delivered only if configured                                                         |
| GET         | `/admin/health`                   | Heartbeats, queue failures, restrictions and notification delivery status                            |
| POST        | `/admin/jobs/{id}/retry`          | Audited retry of failed outbox job                                                                   |

Publication requires administrator review, confirmation, an explanation tied to a competition rule, and a separate publish action. Operational alerts cannot become public team violations. Appeals are private; their status is public. Overturning unpublishes immediately. Every public response is `no-store`.

## Generator SDK and authoring

`locked_core.CONTRACT_VERSION` is 1. An approved generator receives immutable `AssignmentInput(assignment_id, team_id, challenge_id, revision, seed, flag)` and returns `ArtifactOutput(filename, content, content_type)`. It must be deterministic, bounded, reviewed code; output is a single safe file of at most 16 MiB. Seed and flag remain stable for the published revision.

Generator identifiers include their version (`forensic-v1`). Publish a new identifier/revision whenever generator behavior or solve steps change; never change an approved identifier's behavior in place. Artifact caching is scoped to the immutable assignment and selected generator version. Failed/partial output is never downloadable.

The challenge manifest selects approved `generator` and/or `template`, protocol (`web` or `tcp`), `cpu`, `memory_mb`, `pids`, and optional `milestone`. Catalog entries declare the approved image, service port and protocol. Flag placement for contract v1 is fixed: the generator receives `AssignmentInput.flag`; an instance receives `LOCKED_FLAG` as its own environment value. Authors place this value inside the puzzle's intended solve path. The root filesystem is read-only; temporary storage is `/tmp`, limited to 16 MiB. No arbitrary Docker flags, mounts, ports, or uploaded executable packages are accepted.

## Runner management

`PUT /manage/v1/instances/{id}` accepts:

```json
{
  "version": 1,
  "generation": 1,
  "template": "web-example",
  "flag": "<private assigned flag>",
  "seed": "<stable assignment seed>",
  "expires_at": "2026-10-06T12:30:00Z",
  "cpu": 0.5,
  "memory_mb": 256,
  "pids": 64
}
```

Only trusted management callers receive/send this material. A successful start returns status/generation. Repeated starts of the same live generation are idempotent. Capacity exhaustion returns 429 and retains the queued platform job; it does not consume provisioning retry attempts. Stale or stopped generations cannot be resurrected.

`PATCH /manage/v1/instances/{id}` accepts `generation`, `expires_at`. `DELETE` accepts `generation` and records a durable stop tombstone. `GET /manage/v1/health` reconciles expired/stopped containers and returns capacity plus live instance IDs/generations. State is persisted on the runner volume.

Platform lifecycle: `queued → starting → running`; reset increments generation and requeues; stop/expiry/revision enters `stopping → stopped/expired`. Provisioning retries use the outbox lease and generation. Recovery marks disappeared resources failed and lets the team restart, with stable content and revoked prior access.

## Gateway authorization and callbacks

`POST /service/authorize` accepts `token`, `instance_id`, and optionally `exchange: true`. A single-use ticket exchange returns an opaque user/team/instance/generation-bound session token. Subsequent authorization uses that session. Authentication checks live membership, bans, email verification, visibility, prerequisites, competition state, generation, lease and revocation. Tickets, sessions and service credentials never reach challenge applications.

Web access exchanges a ticket using POST `/_locked/open`, then redirects to `/` with a Secure, HttpOnly, host-only `__Host-locked` cookie. Authenticated TCP uses WebSocket `/_locked/tcp`, a one-time Bearer ticket and no browser Origin; the CLI exposes it only on `127.0.0.1`. TCP authorization is refreshed every five seconds.

`POST /service/events` accepts a stable `event_id` (max 64 characters), `kind: milestone`, `instance_id`, `generation`, and a short identifier `name`. Repeated callbacks deduplicate the event ID; wrong generations are rejected. Server timestamps/correlation IDs are authoritative. `emit_milestone(name)` writes a bounded SDK marker, which the runner parses without forwarding raw logs. Milestones remain explicitly untrusted; missing telemetry creates low-confidence review only and reports coverage/heartbeat information.

## Reliable notifications

High-severity incidents and restriction/release events write their notification jobs in the same database transaction as evidence. Claims have five-minute leases; ordinary failures retry up to five times with backoff. Capacity deferrals remain pending. A watchdog can deliver notifications independently of the provisioning worker.

HTTPS destinations must match an operator-approved hostname and resolve exclusively to public addresses. Deliveries pin the validated address, retain TLS hostname verification, and reject redirects. Generic JSON includes version 1; Slack/Discord wrap the same redacted explanation. Every delivery supplies `Idempotency-Key`. Delivery is at least once: receivers must deduplicate, since a network success followed by a local crash can retry. Dashboard delivery states distinguish pending, processing, completed, skipped and failed.
