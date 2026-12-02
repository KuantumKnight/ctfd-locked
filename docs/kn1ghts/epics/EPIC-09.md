# EPIC-09 — Standings, wanted board and Fair Play

Status: Ready only after EPIC-08 demo and merge. Lead: Developer A. Exactly five stories. Read [build bible](../BUILD_BIBLE.md), [event contract](../EVENT_CONTRACT.md), [implementation contract](../IMPLEMENTATION_CONTRACT.md), [design system](../DESIGN_SYSTEM.md). Paths below are relative to the owner root in the build bible unless explicitly existing or docs/test paths. Only A touches shared server wiring; only B touches plugin presentation. Both may work simultaneously against the frozen contract.

## EPIC-09-01 — Authoritative leaderboard and freeze [Developer A]

**User story:** As a platform operator or participant, I need authoritative leaderboard and freeze so the event workflow is reliable and usable.

**Owned paths:** fairplay.py,projections.py,api.py. Do not edit the other developer's files.

**Implementation:** Use native CTFd scores and approved tie policy; snapshot freeze; scoped staff live view.

**Acceptance:** Tie/freeze/pagination stable, score totals reconcile, hidden/disqualified policy applied.

- [ ] Implement on epic/09-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-09-02 — Standings interface [Developer B]

**User story:** As a participant or authorized staff member, I need standings interface so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/leaderboard.html,static/js/standings.js. Do not edit the other developer's files.

**Implementation:** Accessible rank table, snapshot/freeze metadata, refresh/error; native scoreboard unchanged semantically.

**Acceptance:** Both modes show same public snapshot; keyboard and mobile table usable.

- [ ] Implement on epic/09-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-09-03 — Existing Fair Play adapter and case policy [Developer A]

**User story:** As a platform operator or participant, I need existing fair play adapter and case policy so the event workflow is reliable and usable.

**Owned paths:** fairplay.py,existing Locked decision/appeal adapters. Do not edit the other developer's files.

**Implementation:** Reuse incidents/restrictions/appeals; only reviewed public decisions; second reviewer for score changes/disqualification, audit reversal.

**Acceptance:** Raw signals not public, temporary restriction retained, reviewer scope and appeal reversal tests pass.

- [ ] Implement on epic/09-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-09-04 — Wanted posters and appeal status [Developer B]

**User story:** As a participant or authorized staff member, I need wanted posters and appeal status so the event workflow is reliable and usable.

**Owned paths:** templates/kn1ghts/board.html,static/assets/,static/js/board.js. Do not edit the other developer's files.

**Implementation:** Poster cards with status stamps, upheld crossed/torn, pending appeal, overturned restored correction; link existing appeal flow.

**Acceptance:** No raw evidence; status communicated by text; reinstatement visual and rank refresh correct.

- [ ] Implement on epic/09-b branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## EPIC-09-05 — End-to-end case reconciliation [Developer A]

**User story:** As a platform operator or participant, I need end-to-end case reconciliation so the event workflow is reliable and usable.

**Owned paths:** tests/kn1ghts/server/,fairplay.py. Do not edit the other developer's files.

**Implementation:** Simulate case review, sanction, appeal, reversal; reconcile score and public projection; privacy retention.

**Acceptance:** False positive restored through approved workflow; audit preserved, both modes reflect decision.

- [ ] Implement on epic/09-a branch; cite this ID in commit/PR.
- [ ] Add owner-specific regression evidence and handle negative/error states.
- [ ] Each owner self-reviews and may merge their own PR after required CI, local story acceptance, and integration verification pass. Cross-review is encouraged and optional.

## Epic demo and handoff

Both developers demonstrate all five acceptance conditions from a fresh merged checkout using synthetic content. A verifies server/Locked regressions relevant to this slice; B verifies fixture and real adapter, keyboard/mobile, loading/error states. Record commit, test command/output, screenshots where useful, and unresolved defects. Do not move to next epic until both sides pass. No known authorization, confidentiality or scoring flaw may be waived.
