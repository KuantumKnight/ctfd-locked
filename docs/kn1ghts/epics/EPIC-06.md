# EPIC-06 — Dossier experience and polished room

Status: Ready only after EPIC-05 demo and merge. Lead: Developer B. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-06-01 — Room scene polish [Developer B]

**User story:** As a participant or authorized staff member, I need room scene polish so the event workflow is reliable and usable.

**Owned paths:** static/assets/,static/css/room.css,templates/kn1ghts/room.html. Do not edit the other developer's files.

**Implementation:** Adapt SVG scene with responsive hotspots and subtle motion, top navigation, art fallback.

**Acceptance:** All controls reachable with keyboard/mobile, 44px targets, no arrow movement, reduced motion.

- [ ] Implement on epic/06-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-06-02 — Dossier reading experience [Developer B]

**User story:** As a participant or authorized staff member, I need dossier reading experience so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/dossier.html,static/css/dossier.css,static/js/missions.js. Do not edit the other developer's files.

**Implementation:** Implement paper panel, authorized sections/assets, progress, sealed/current/accepted states, direct links and focus.

**Acceptance:** No hidden future stages; 375px readable, Back restores focus, slow network retry.

- [ ] Implement on epic/06-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-06-03 — Scoped section and asset projection [Developer A]

**User story:** As a platform operator or participant, I need scoped section and asset projection so the event workflow is reliable and usable.

**Owned paths:** projections.py,missions.py,policy.py. Do not edit the other developer's files.

**Implementation:** Validate per-section release predicates, safe asset allowlist, sanitize approved body and URL schemes.

**Acceptance:** Unreleased section absent from JSON/HTML; XSS fixture rendered safely; private file checks remain.

- [ ] Implement on epic/06-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-06-04 — Accessibility and performance [Developer B]

**User story:** As a participant or authorized staff member, I need accessibility and performance so the event workflow is reliable and usable.

**Owned paths:** static/css/,tests/kn1ghts/ui/. Do not edit the other developer's files.

**Implementation:** Remove unnecessary dependencies; test focus, zoom, transcript, missing art, slow network; use local SVGs.

**Acceptance:** No core action depends on media; keyboard path and screen reader labels; no avoidable startup requests.

- [ ] Implement on epic/06-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-06-05 — Projection regression and route parity [Developer A]

**User story:** As a platform operator or participant, I need projection regression and route parity so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/server/,api.py. Do not edit the other developer's files.

**Implementation:** Assert exact allowed fields, deep links, revision refresh and both-mode parity; feature flag.

**Acceptance:** Two synthetic teams see correct progress and content, no accidental prefetch or HTML metadata leaks.

- [ ] Implement on epic/06-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
