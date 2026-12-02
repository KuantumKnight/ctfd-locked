# EPIC-07 — Spy phone, team directory and announcements

Status: Ready only after EPIC-06 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-07-01 — Team and directory projection [Developer A]

**User story:** As a platform operator or participant, I need team and directory projection so the event workflow is reliable and usable.

**Owned paths:** phone.py,projections.py,api.py. Do not edit the other developer's files.

**Implementation:** Own-team max three ordered occupied member slots, scoped links, public other teams only; enforce roster policy.

**Acceptance:** 1/2/3 slots correct; no private emails/tokens or cross-team links; membership changes reflected.

- [ ] Implement on epic/07-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-07-02 — Phone team and directory tabs [Developer B]

**User story:** As a participant or authorized staff member, I need phone team and directory tabs so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/phone.html,static/js/phone.js,static/css/phone.css. Do not edit the other developer's files.

**Implementation:** Design device panel, member cards and public team list, empty and pagination states.

**Acceptance:** One/two/three member fixtures render correct order, mobile and keyboard pass.

- [ ] Implement on epic/07-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-07-03 — Announcements and reads [Developer A]

**User story:** As a platform operator or participant, I need announcements and reads so the event workflow is reliable and usable.

**Owned paths:** models.py,migrations/,phone.py,jobs.py. Do not edit the other developer's files.

**Implementation:** Immutable revisions, team/all audience, scheduled expiry, idempotent per-user read, authorized unread filter.

**Acceptance:** Future/other-team/expired messages absent; repeated read stable; same unread count across modes.

- [ ] Implement on epic/07-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-07-04 — Inbox and notification badges [Developer B]

**User story:** As a participant or authorized staff member, I need inbox and notification badges so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/phone.html,static/js/notifications.js. Do not edit the other developer's files.

**Implementation:** Unread indicators, severity text, click-to-read, reconnect, authorized links, no audio dependency.

**Acceptance:** Inbox and badge update on refresh and mode switch; error recovery preserves state.

- [ ] Implement on epic/07-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-07-05 — Staff announcement UI and integrated demo [Developer B]

**User story:** As a participant or authorized staff member, I need staff announcement ui and integrated demo so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/admin.html,static/js/announcements.js,tests/kn1ghts/ui/. Do not edit the other developer's files.

**Implementation:** Publish targeted synthetic message using A contract, validate form and show delivery result.

**Acceptance:** Two teams demonstrate isolation and read persistence; staff failure surfaced without assuming delivery.

- [ ] Implement on epic/07-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
