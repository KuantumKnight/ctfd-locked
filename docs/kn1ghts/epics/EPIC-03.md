# EPIC-03 — Mission model, waves and safe redaction

Status: Ready only after EPIC-02 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-03-01 — Mission, stage and revision persistence [Developer A]

**User story:** As a platform operator or participant, I need mission, stage and revision persistence so the event workflow is reliable and usable.

**Owned paths:** models.py,migrations/,missions.py. Do not edit the other developer's files.

**Implementation:** Implement ordered stage references, min five, expandable authors, immutable publish revision, separately curated teaser.

**Acceptance:** Reject duplicate/order invalid/under-five stages; migration verified on MariaDB; extra mission accepted.

- [ ] Implement on epic/03-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-03-02 — Atomic schedule/publication [Developer A]

**User story:** As a platform operator or participant, I need atomic schedule/publication so the event workflow is reliable and usable.

**Owned paths:** waves.py,jobs.py,commands.py. Do not edit the other developer's files.

**Implementation:** Implement draft/schedule/publish/cancel/withdraw, UTC durable command keys, audit and outbox.

**Acceptance:** Duplicate workers publish once; failed publish leaves prior revision; future due time not published early.

- [ ] Implement on epic/03-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-03-03 — Sealed and released case list [Developer B]

**User story:** As a participant or authorized staff member, I need sealed and released case list so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/dossier.html,static/js/missions.js. Do not edit the other developer's files.

**Implementation:** Build list/detail states against curated fixture; loading/empty/withdrawn; no CSS-redaction of actual content.

**Acceptance:** Before publication shows approved teaser only; absent mission not rendered; on publish refresh shows allowed sections.

- [ ] Implement on epic/03-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-03-04 — Shared policy and projections [Developer A]

**User story:** As a platform operator or participant, I need shared policy and projections so the event workflow is reliable and usable.

**Owned paths:** policy.py,projections.py,api.py,native adapters. Do not edit the other developer's files.

**Implementation:** Enforce wave entitlement and allowlists on list/detail/search/native routes; no private IDs/assets in teaser.

**Acceptance:** Anonymous/future/withdrawn/direct URL matrix denies; HTML and API snapshots contain exact fields.

- [ ] Implement on epic/03-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-03-05 — Staff wave prototype and live demo [Developer B]

**User story:** As a participant or authorized staff member, I need staff wave prototype and live demo so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/admin.html,static/js/waves.js. Do not edit the other developer's files.

**Implementation:** Implement scoped staff controls for schedule/cancel/publish/withdraw and version errors, A endpoint.

**Acceptance:** Staff publishes synthetic wave; two players observe permitted state; conflict refresh; player cannot access staff actions.

- [ ] Implement on epic/03-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
