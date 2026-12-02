# EPIC-04 — Sequential challenge progression and scores

Status: Ready only after EPIC-03 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-04-01 — Authoritative stage policy [Developer A]

**User story:** As a platform operator or participant, I need authoritative stage policy so the event workflow is reliable and usable.

**Owned paths:** progression.py,policy.py. Do not edit the other developer's files.

**Implementation:** Resolve team and earlier accepted required stages; map native challenge refs; deny direct future stage actions.

**Acceptance:** Only first eligible stage; after accepted solve next only; two teammates share state.

- [ ] Implement on epic/04-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-04-02 — Native attempt integration [Developer A]

**User story:** As a platform operator or participant, I need native attempt integration so the event workflow is reliable and usable.

**Owned paths:** progression.py, existing challenges API adapter. Do not edit the other developer's files.

**Implementation:** Use CTFd flag verification and Locked team assignment; transaction ordering, idempotency, restriction and rate enforcement.

**Acceptance:** Concurrent correct submits produce one score; incorrect no progression; duplicate stable; denied no write.

- [ ] Implement on epic/04-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-04-03 — Challenge view and submit [Developer B]

**User story:** As a participant or authorized staff member, I need challenge view and submit so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/dossier.html,static/js/challenge.js. Do not edit the other developer's files.

**Implementation:** Render current challenge, permitted hints/resources, flag input, pending/result, refresh progress; avoid submission echo.

**Acceptance:** Correct/incorrect/already solved/429/reconnect states; no double-click score; keyboard works.

- [ ] Implement on epic/04-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-04-04 — Native route coverage [Developer A]

**User story:** As a platform operator or participant, I need native route coverage so the event workflow is reliable and usable.

**Owned paths:** native adapters,tests/kn1ghts/server/. Do not edit the other developer's files.

**Implementation:** Apply entitlement to list/detail/attempt/hints/files/solutions/ratings/unlocks as applicable; map staff exemption.

**Acceptance:** Direct native APIs cannot reveal future content or mutate progress; existing score regression passes.

- [ ] Implement on epic/04-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-04-05 — Native and immersive parity demo [Developer B]

**User story:** As a participant or authorized staff member, I need native and immersive parity demo so the event workflow is reliable and usable.

**Owned paths:** static/js/api.js,tests/kn1ghts/ui/. Do not edit the other developer's files.

**Implementation:** Wire same authoritative attempt/progress in both modes; native UI remains native; test mode switch mid-case.

**Acceptance:** Solve stages 1–2 across modes, same score and stage, locked details not prefetched.

- [ ] Implement on epic/04-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
