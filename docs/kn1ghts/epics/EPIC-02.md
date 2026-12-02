# EPIC-02 — Real authentication, teams and onboarding

Status: Ready only after EPIC-01 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-02-01 — Native identity and membership cap [Developer A]

**User story:** As a platform operator or participant, I need native identity and membership cap so the event workflow is reliable and usable.

**Owned paths:** onboarding.py, existing auth/team adapters. Do not edit the other developer's files.

**Implementation:** Reuse upstream register/login/CSRF; enforce max three active members atomically on join and invite; preserve freeze semantics.

**Acceptance:** Fourth member denied including simultaneous joins; session rotation and local return validated.

- [ ] Implement on epic/02-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-02-02 — Recruitment and badge login [Developer B]

**User story:** As a participant or authorized staff member, I need recruitment and badge login so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/register.html,login.html,static/js/auth.js. Do not edit the other developer's files.

**Implementation:** Style actual CTFd forms; render upstream validation and recovery; badge scan only after success.

**Acceptance:** Bad credentials do not animate unlock; real registration/sign-in works with keyboard/mobile.

- [ ] Implement on epic/02-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-02-03 — Persistent intro, rules and preference [Developer A]

**User story:** As a platform operator or participant, I need persistent intro, rules and preference so the event workflow is reliable and usable.

**Owned paths:** models.py,migrations/,onboarding.py,api.py. Do not edit the other developer's files.

**Implementation:** Implement revision ack and intro checkpoint, mode preferences; rules gate on all relevant protected routes.

**Acceptance:** Skip persists across reload/relogin; new rules revision requires ack; no protected access before ack; no client authority.

- [ ] Implement on epic/02-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-02-04 — Director tutorial and rules screen [Developer B]

**User story:** As a participant or authorized staff member, I need director tutorial and rules screen so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/rules.html,room.html,static/js/intro.js. Do not edit the other developer's files.

**Implementation:** Implement storyboard highlights, Enter/skip, real acceptance, transcript, reduced motion; add mode switch to native destination.

**Acceptance:** First login only; skip opens rules; reload resumes; explicit acceptance required; no arrow navigation.

- [ ] Implement on epic/02-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-02-05 — Native parity and integration checks [Developer A]

**User story:** As a platform operator or participant, I need native parity and integration checks so the event workflow is reliable and usable.

**Owned paths:** policy.py,tests/kn1ghts/server/. Do not edit the other developer's files.

**Implementation:** Connect native routes to rules/membership gating and preferences; confirm no bypass by direct API.

**Acceptance:** Both modes same identity and ack; expired session redirects; direct protected routes denied; demo with 2 teams.

- [ ] Implement on epic/02-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
