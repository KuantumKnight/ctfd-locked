# EPIC-05 — Locked artifacts, private instances and resource protection

Status: Ready only after EPIC-04 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-05-01 — Artifact entitlement adapter [Developer A]

**User story:** As a platform operator or participant, I need artifact entitlement adapter so the event workflow is reliable and usable.

**Owned paths:** locked_adapter.py, existing Locked routes. Do not edit the other developer's files.

**Implementation:** Gate personalized artifact request and download, manifest and native file delivery; no public object keys.

**Acceptance:** Cross-team and future artifact requests denied, entitled team obtains correct personalized bytes; no-store.

- [ ] Implement on epic/05-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-05-02 — Runner instance and grant lifecycle [Developer A]

**User story:** As a platform operator or participant, I need runner instance and grant lifecycle so the event workflow is reliable and usable.

**Owned paths:** locked_adapter.py, existing Locked routes/jobs. Do not edit the other developer's files.

**Implementation:** Gate instance start/stop/status/ticket and gateway grant; preserve service auth; recheck on withdrawal and queue cleanup.

**Acceptance:** Future or wrong team cannot start or obtain grant; withdrawal denies new grants and cleanup verified within configured bound.

- [ ] Implement on epic/05-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-05-03 — Artifact and instance controls [Developer B]

**User story:** As a participant or authorized staff member, I need artifact and instance controls so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/dossier.html,static/js/resources.js. Do not edit the other developer's files.

**Implementation:** Render permitted download/instance lifecycle, loading/timeout/retry, gateway instructions; no secret persistence.

**Acceptance:** Entitled user can download/start/stop; expired state safely refreshes; no leaked URLs before release.

- [ ] Implement on epic/05-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-05-04 — Cache and storage integration [Developer A]

**User story:** As a platform operator or participant, I need cache and storage integration so the event workflow is reliable and usable.

**Owned paths:** policy.py,tests/kn1ghts/server/,deployment adapter. Do not edit the other developer's files.

**Implementation:** Check proxy/storage/CDN private rules, native URLs, worker race and grants; isolate platform/runner credentials.

**Acceptance:** Two-team cache test, withdrawal race and private routing integration pass on Linux runner stack.

- [ ] Implement on epic/05-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-05-05 — Real resource parity demo [Developer B]

**User story:** As a participant or authorized staff member, I need real resource parity demo so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/ui/,static/js/api.js. Do not edit the other developer's files.

**Implementation:** Exercise existing Locked resources through both modes; handle service outages and revoked grants.

**Acceptance:** Same artifact entitlement in both modes; failure understandable, native fallback works.

- [ ] Implement on epic/05-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
