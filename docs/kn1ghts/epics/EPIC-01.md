# EPIC-01 — Prototype + executable foundation

Status: Complete. Integration signed off on PR #6 and the Windows browser harness follow-up merged in PR #9. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-01-01 — Bootstrap and event config [Developer A]

**User story:** As a platform operator or participant, I need bootstrap and event config so the event workflow is reliable and usable.

**Owned paths:** config.py,api.py. Do not edit the other developer's files.

**Implementation:** Add feature-flagged public bootstrap using UTC server clock; fixture event start and safe viewer shape, no challenge data; wire plugin in existing loader.

**Acceptance:** GET bootstrap as anonymous/authenticated returns contract; start timestamp equals 03:30Z; disabled flag preserves native CTFd; existing Locked smoke passes.

- [x] Implement on epic/01-a branch; cite this ID in commit/PR.
- [x] Add owner-specific regression evidence and handle negative/error states.
- [x] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-01-02 — Landing and visual tokens [Developer B]

**User story:** As a participant or authorized staff member, I need landing and visual tokens so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/landing.html,static/css/,static/assets/. Do not edit the other developer's files.

**Implementation:** Port reference agency art, countdown and registration/sign-in links; no auth simulation outside prototype; responsive layout.

**Acceptance:** At 375 and 1440px timer formats correctly; zero shows event state without unlocking content; art failure leaves links.

- [x] Implement on epic/01-b branch; cite this ID in commit/PR.
- [x] Add owner-specific regression evidence and handle negative/error states.
- [x] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-01-03 — Clickable room shell [Developer B]

**User story:** As a participant or authorized staff member, I need clickable room shell so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/shell.html,room.html,static/js/room.js. Do not edit the other developer's files.

**Implementation:** Build room art hotspots and top nav with fixture routes, keyboard focus and native-mode placeholder; mock data explicitly labeled.

**Acceptance:** Desk/phone/board open and back works; keyboard and reduced-motion pass; no hidden live content.

- [x] Implement on epic/01-b branch; cite this ID in commit/PR.
- [x] Add owner-specific regression evidence and handle negative/error states.
- [x] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-01-04 — Safe shell mounting and test fixture [Developer A]

**User story:** As a platform operator or participant, I need safe shell mounting and test fixture so the event workflow is reliable and usable.

**Owned paths:** **init**.py,projections.py,tests/kn1ghts/server/. Do not edit the other developer's files.

**Implementation:** Register plugin blueprint and safe synthetic fixture configuration; scope routes; isolate fixture from production; run local stack.

**Acceptance:** Fresh local startup serves feature-flagged shell; production config rejects fixture mode; upstream login works.

- [x] Implement on epic/01-a branch; cite this ID in commit/PR.
- [x] Add owner-specific regression evidence and handle negative/error states.
- [x] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-01-05 — Adapter and demo [Developer B]

**User story:** As a participant or authorized staff member, I need adapter and demo so the event workflow is reliable and usable.

**Owned paths:** static/js/api.js,tests/kn1ghts/ui/. Do not edit the other developer's files.

**Implementation:** Implement mock and real bootstrap adapter with loading/error states; wire shell to A endpoint; record demo.

**Acceptance:** Both developers can open landing and room fixture; failed fetch shows retry; same adapter interface for next epic.

- [x] Implement on epic/01-b branch; cite this ID in commit/PR.
- [x] Add owner-specific regression evidence and handle negative/error states.
- [x] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
