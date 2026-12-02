# EPIC-11 — Release candidate and mock CTF

Status: Ready only after EPIC-10 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-11-01 — Full authorization and race suite [Developer A]

**User story:** As a platform operator or participant, I need full authorization and race suite so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/server/, CI owned by A. Do not edit the other developer's files.

**Implementation:** Run existing Locked regressions plus route matrix, session/team/wave/stage/asset/grant/cache/concurrency and XSS tests on production-like DB.

**Acceptance:** No known bypass/leak/double score; failures block promotion; attach sanitized results and commit.

- [ ] Implement on epic/11-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-11-02 — Visual, accessibility and parity regression [Developer B]

**User story:** As a participant or authorized staff member, I need visual, accessibility and parity regression so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/ui/,static/. Do not edit the other developer's files.

**Implementation:** Run mobile/desktop keyboard, reduced motion, failure cases, both modes and asset review; fix within owned paths.

**Acceptance:** Complete solve and staff workflows without blocked core action; no secrets in builds; no console errors.

- [ ] Implement on epic/11-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-11-03 — Deployment and load/restore rehearsal [Developer A]

**User story:** As a platform operator or participant, I need deployment and load/restore rehearsal so the event workflow is reliable and usable.

**Owned paths:** deployment config, tests/kn1ghts/server/. Do not edit the other developer's files.

**Implementation:** Use platform/runner separation, TLS, private storage, secrets, resource limits, monitoring; measure realistic peak and restore.

**Acceptance:** Document capacity thresholds and observed latency/error rates; restore reconciles scores/revisions; rollback tested.

- [ ] Implement on epic/11-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-11-04 — Participant and staff walkthrough [Developer B]

**User story:** As a participant or authorized staff member, I need participant and staff walkthrough so the event workflow is reliable and usable.

**Owned paths:** docs/kn1ghts/prototype/README.md, UI tests. Do not edit the other developer's files.

**Implementation:** Run mock registration, intro/rules, wave, solve, resources, phone, appeals, outro with synthetic teams; log defects.

**Acceptance:** Both developers can reproduce all screens and fallback; no unresolved functional blockers.

- [ ] Implement on epic/11-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-11-05 — Release candidate and go/no-go [Developer A]

**User story:** As a platform operator or participant, I need release candidate and go/no-go so the event workflow is reliable and usable.

**Owned paths:** deployment, release evidence. Do not edit the other developer's files.

**Implementation:** Resolve mandatory config, review permissions and operational roles, finalize immutable candidate, obtain organizer approval; keep feature flag until signoff.

**Acceptance:** All 55 stories verified; production config approved; no known critical/security integrity defects; rehearsal and rollback evidence linked.

- [ ] Implement on epic/11-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
