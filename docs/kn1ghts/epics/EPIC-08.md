# EPIC-08 — Author tooling and content workflow

Status: Backend work may start on an isolated branch during EPIC-07. Merge only after EPIC-07 passes integrated acceptance. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-08-01 — Author role and draft ownership [Developer A]

**User story:** As a platform operator or participant, I need author role and draft ownership so the event workflow is reliable and usable.

**Owned paths:** authors.py,policy.py,api.py. Do not edit the other developer's files.

**Implementation:** Scope author drafts, allow multiple missions per author and new authors; operator publication separate.

**Acceptance:** Author cannot edit another draft or publish; nine initial authors not max; additional author/mission supported.

- [ ] Implement on epic/08-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-08-02 — Author editor [Developer B]

**User story:** As a participant or authorized staff member, I need author editor so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/author.html,static/js/author.js. Do not edit the other developer's files.

**Implementation:** Form for title/teaser/dossier sections/ordered refs/wave/assets/optional scene; plain validation and draft save.

**Acceptance:** Reorder and save synthetic five-stage draft, stale version recovery; no live material in static.

- [ ] Implement on epic/08-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-08-03 — Manifest and validation [Developer A]

**User story:** As a platform operator or participant, I need manifest and validation so the event workflow is reliable and usable.

**Owned paths:** authors.py,missions.py,models.py. Do not edit the other developer's files.

**Implementation:** Validate min five/order, references, assets/digest, sanitizer, explicit scene exit and preview; reject unsafe content.

**Acceptance:** Broken ref, duplicate challenge, short mission, unapproved URL fail; preview isolated from scoring.

- [ ] Implement on epic/08-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-08-04 — Preview and operator review UI [Developer B]

**User story:** As a participant or authorized staff member, I need preview and operator review ui so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/author.html,admin.html,static/js/preview.js. Do not edit the other developer's files.

**Implementation:** Render anonymous/locked/eligible synthetic previews, validation report, approve and wave assignment.

**Acceptance:** Compare teaser vs release preview; no preview from player session; staff can see validation errors.

- [ ] Implement on epic/08-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-08-05 — Revision and publish integration [Developer A]

**User story:** As a platform operator or participant, I need revision and publish integration so the event workflow is reliable and usable.

**Owned paths:** commands.py,waves.py,tests/kn1ghts/server/. Do not edit the other developer's files.

**Implementation:** Immutable approved revision, impact report on live change, audit rollback/withdrawal; test multiple missions.

**Acceptance:** Two authors submit independent missions; operator publishes approved revision; old solves preserved or explicitly reconciled.

- [ ] Implement on epic/08-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Use the [authoring API handoff](EPIC-08-API.md) for editor and operator endpoints and synthetic examples.

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
