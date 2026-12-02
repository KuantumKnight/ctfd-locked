# EPIC-08 authoring API for Developer B

Use `/api/v1/kn1ghts` with the native CTFd session and `CSRF-Token` on JSON POST/PATCH requests. Responses use `{"success":true,"data":...}` and the standard no-store error envelope. Render authored text with `textContent`. Staff preview is a read-only simulation.

| Method and path                        | Input                                  | Success data                                                             |
| -------------------------------------- | -------------------------------------- | ------------------------------------------------------------------------ |
| GET /author/drafts                     | —                                      | `{items:[draft...]}` with summary fields only                            |
| POST /author/drafts                    | `{slug}`                               | Draft, HTTP 201                                                          |
| GET /author/drafts/{id}                | —                                      | Draft                                                                    |
| PATCH /author/drafts/{id}              | `{expected_version,manifest}`          | Saved draft                                                              |
| POST /author/validate                  | `{manifest}`                           | `{valid:true}`                                                           |
| POST /author/drafts/{id}/submit        | `{expected_version}`                   | Submitted draft                                                          |
| GET /author/drafts/{id}/preview        | `?persona=anonymous\|sealed\|eligible` | Synthetic mission projection                                             |
| POST /staff/authors/{user_id}/grant    | `{enabled,challenge_ids,reason}`       | `{user_id,enabled,challenge_ids}`                                        |
| GET /staff/author-drafts               | —                                      | `{items:[draft...]}` with summary fields only                            |
| GET /staff/author-drafts/{id}          | —                                      | Draft, review history, and approved revisions                            |
| GET /staff/author-drafts/{id}/preview  | `?persona=anonymous\|sealed\|eligible` | Synthetic mission projection                                             |
| GET /staff/author-drafts/{id}/impact   | `?revision_id=42`                      | `{active_revision_id,revision_id,accepted_solves,stage_order_preserved}` |
| POST /staff/author-drafts/{id}/command | `{action,expected_version,reason,...}` | Updated staff draft                                                      |

Create accepts a lowercase slug with hyphen-separated components. The grant authorizes one account and the CTFd challenge IDs it may reference. Disable a grant with `enabled:false` and an empty list. Native CTFd administrators are publication operators. An operator who also holds an author grant needs another operator to review their own submission.

A draft summary includes `id`, `author_id`, `slug`, `version`, `state`, `mission_id`, and `revision_id`. Detail includes `manifest`, initially null. States are `draft`, `submitted`, `rejected`, and `approved`. Submit freezes editing until review. The author can revise a rejected or approved submission, opening a new draft version. Staff can view submissions and prior decisions. Working manifests remain private to their owners until submitted.

```json
{
  "success": true,
  "data": {
    "id": 12,
    "author_id": 19,
    "slug": "training-file",
    "version": 2,
    "state": "draft",
    "mission_id": null,
    "revision_id": null,
    "manifest": {
      "title": "Training file",
      "public_teaser": {
        "title": "Sealed training file",
        "teaser": "A practice file is pending."
      },
      "sections": [
        { "heading": "Briefing", "body": "Review the synthetic evidence." }
      ],
      "stages": [
        { "ordinal": 1, "challenge_id": 51 },
        { "ordinal": 2, "challenge_id": 52 },
        { "ordinal": 3, "challenge_id": 53 },
        { "ordinal": 4, "challenge_id": 54 },
        { "ordinal": 5, "challenge_id": 55 }
      ],
      "scene": { "body": "Training complete.", "exit": "dossier" }
    }
  }
}
```

The manifest requires title, at least one section, and 5–100 consecutive stages with distinct granted challenge IDs. `public_teaser` can be null. A section can carry `release:{"stage":2,"state":"available"}` or `"solved"` and up to six assets across the dossier. Asset fields are `kind`, `label`, `filename`, `media_type`, `content_base64`, `sha256`, `source`, `license` and optional `source_url`. Label supplies the accessible description. Source and license record attribution and rights. Optional source URLs are HTTPS attribution metadata. Allowed asset formats are PNG, JPEG and WebP illustrations, and plain UTF-8 text attachments (`application/octet-stream`, `.txt`). The supplied lowercase SHA-256 identifies the decoded upload. The server verifies the digest and strips illustration metadata before computing the stored digest. The optional plain-text scene accepts `body` and an explicit `exit` of `dossier` or `room`.

Anonymous preview returns `{"persona":"anonymous","mission":null}`. Sealed preview uses the teaser allowlist, or null when there is no teaser. Eligible preview gives first-stage availability and entitled section text, with empty asset IDs and no playable references. It returns the optional scene separately for the editor to preview. Example eligible data:

```json
{
  "persona": "eligible",
  "mission": {
    "slug": "training-file",
    "state": "released",
    "title": "Training file",
    "sections": [
      {
        "id": 1,
        "heading": "Briefing",
        "body": "Review the synthetic evidence.",
        "asset_ids": []
      }
    ],
    "stages": [{ "ordinal": 1, "state": "available" }]
  },
  "scene": { "body": "Training complete.", "exit": "dossier" }
}
```

Every staff command requires a reason. `reject` returns a submission for editing. `approve` requires `wave_id` (null to create a wave), plus `expected_wave_version` when selecting a wave. Existing missions keep their wave. Approval freezes a revision. Publish or schedule the initial revision using the existing staff wave command endpoint. A live wave uses `activate` with `revision_id` and `expected_wave_version`; activation preserves the stage order and accepted solves. `withdraw` requires `expected_wave_version` and withdraws this mission. `rollback` requires a previously published `revision_id` and `expected_wave_version`, and can restore a withdrawn mission in a published wave. Wave-wide withdrawal remains available through the existing wave command. Staff detail includes `wave_id`, `wave_version`, `active_revision_id`, `revisions` entries with `id,number,digest,published_at`, and `history` entries with `action,actor_id,created_at,details`.

Requests can be up to 5 MiB. Larger requests return 413. 401 requires sign-in, 403 indicates missing author/operator permission, 404 is opaque for drafts outside the caller's scope, and 409 indicates stale versions, workflow or publication conflicts. A 422 manifest response adds field-specific errors:

```json
{
  "success": false,
  "error": {
    "code": "invalid_manifest",
    "message": "Correct the highlighted fields.",
    "request_id": "synthetic-request",
    "details": [
      {
        "path": "stages.2.challenge_id",
        "code": "invalid_stage",
        "message": "Use a distinct stage from your assigned challenges."
      }
    ]
  }
}
```
