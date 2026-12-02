# EPIC-10 — Completion, outro and event closing

Status: Ready only after EPIC-09 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-10-01 — Designated completion policy [Developer A]

**User story:** As a platform operator or participant, I need designated completion policy so the event workflow is reliable and usable.

**Owned paths:** completion.py,models.py,policy.py. Do not edit the other developer's files.

**Implementation:** Use organizer-designated mission set/revision and final release gate, not hardcoded nine; derive from solves.

**Acceptance:** No early outro while required future mission exists; all designated complete enables; late addition handled by reviewed revision.

- [ ] Implement on epic/10-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-10-02 — Outro and completion summary [Developer B]

**User story:** As a participant or authorized staff member, I need outro and completion summary so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/outro.html,static/js/outro.js. Do not edit the other developer's files.

**Implementation:** Director closing scene, skip/checkpoint, fallback summary, navigation back to standings.

**Acceptance:** Only eligible response renders scene; skip persists; failed art readable; no replay automatic.

- [ ] Implement on epic/10-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-10-03 — Event window and recovery semantics [Developer A]

**User story:** As a platform operator or participant, I need event window and recovery semantics so the event workflow is reliable and usable.

**Owned paths:** config.py,completion.py,waves.py,jobs.py. Do not edit the other developer's files.

**Implementation:** Enforce close/freeze rules, pending attempts ordering, retries and recovery; private event config mandatory.

**Acceptance:** Boundary tests before/at/after close, duplicate jobs stable; no mutation after close; restore retains state.

- [ ] Implement on epic/10-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-10-04 — Finished-event UI [Developer B]

**User story:** As a participant or authorized staff member, I need finished-event ui so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/landing.html,dossier.html,leaderboard.html,static/js/. Do not edit the other developer's files.

**Implementation:** Render upcoming/open/closed, final snapshot and completed case stamps; handle stale/network state.

**Acceptance:** No client release at timer zero, closed attempt disabled with server authoritative denial; both modes summary.

- [ ] Implement on epic/10-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-10-05 — Completion cross-mode demo [Developer B]

**User story:** As a participant or authorized staff member, I need completion cross-mode demo so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/ui/,static/js/api.js. Do not edit the other developer's files.

**Implementation:** Run synthetic final case, switch modes, resume outro and summary after reload.

**Acceptance:** Progress and score unchanged across mode/reload; no early completion or automatic replay.

- [ ] Implement on epic/10-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
