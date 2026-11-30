# Sequential build board

11 epics × five stories = 55 stories. These Markdown checklists are the canonical backlog; optional GitHub Issues/Project can mirror IDs, not duplicate sources of truth. No P0 planning-only epic. One active epic; both devs work in parallel within it and demo together.
| Epic | Developer A stories | Developer B stories |
|---|---|---|
| [01 Prototype + executable foundation](epics/EPIC-01.md) | 01, 04 | 02, 03, 05 |
| [02 Real authentication, teams and onboarding](epics/EPIC-02.md) | 01, 03, 05 | 02, 04 |
| [03 Mission model, waves and safe redaction](epics/EPIC-03.md) | 01, 02, 04 | 03, 05 |
| [04 Sequential challenge progression and scores](epics/EPIC-04.md) | 01, 02, 04 | 03, 05 |
| [05 Locked artifacts, private instances and resource protection](epics/EPIC-05.md) | 01, 02, 04 | 03, 05 |
| [06 Dossier experience and polished room](epics/EPIC-06.md) | 03, 05 | 01, 02, 04 |
| [07 Spy phone, team directory and announcements](epics/EPIC-07.md) | 01, 03 | 02, 04, 05 |
| [08 Author tooling and content workflow](epics/EPIC-08.md) | 01, 03, 05 | 02, 04 |
| [09 Standings, wanted board and Fair Play](epics/EPIC-09.md) | 01, 03, 05 | 02, 04 |
| [10 Completion, outro and event closing](epics/EPIC-10.md) | 01, 03 | 02, 04, 05 |
| [11 Release candidate and mock CTF](epics/EPIC-11.md) | 01, 03, 05 | 02, 04 |
States: Ready → In progress → Review → Verified → Done; Blocked with reason. A/B assign yourselves before coding, one story owner. A self-reviews and may merge A-owned PRs without approval after passing required CI; B requires A approval before merging. Both verify the integrated epic. Branch epic/NN-a or epic/NN-b, no shared commits. A owns server wiring/CI/contracts; B owns templates/static/UI tests. Agree API changes in separate A commit before using them. Merge A then B by default; isolated prototype may merge B first. Never merge directly into protected default bypassing checks. At epic close link proof, identify remaining decisions, and start next epic only when merged demo works.
