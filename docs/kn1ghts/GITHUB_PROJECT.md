# GitHub Project setup

- **Proposed project title** ctfd-locked Implementation
- **Owner** Kn1ghts-Org
- **Repository** Kn1ghts-Org/ctfd-locked

Create one organization project linked to the repository. Create or reuse an epic issue for each row below. Use its stable EPIC identifier at the beginning of the issue title. Attach the specification link and create sub-issues from the scoped task IDs as work is planned. Relate each issue to its prerequisites and start unassigned items in Backlog.

| Epic                        | Scope                              | Prerequisites             |
| --------------------------- | ---------------------------------- | ------------------------- |
| [EPIC-01](epics/EPIC-01.md) | Repository audit and foundation    | None                      |
| [EPIC-02](epics/EPIC-02.md) | Secure mission and wave system     | EPIC-01                   |
| [EPIC-03](epics/EPIC-03.md) | Sequential challenge authorization | EPIC-01, EPIC-02          |
| [EPIC-04](epics/EPIC-04.md) | Anti-cheat and Fair Play           | EPIC-01, EPIC-03          |
| [EPIC-05](epics/EPIC-05.md) | Dual interface architecture        | EPIC-01                   |
| [EPIC-06](epics/EPIC-06.md) | Authentication and onboarding      | EPIC-01                   |
| [EPIC-07](epics/EPIC-07.md) | Detective room and navigation      | EPIC-05, EPIC-06          |
| [EPIC-08](epics/EPIC-08.md) | Mission dossiers                   | EPIC-02, EPIC-03, EPIC-05 |
| [EPIC-09](epics/EPIC-09.md) | Spy phone and announcements        | EPIC-02, EPIC-05, EPIC-06 |
| [EPIC-10](epics/EPIC-10.md) | Leaderboard and wanted board       | EPIC-03, EPIC-04, EPIC-05 |
| [EPIC-11](epics/EPIC-11.md) | Author customization and outro     | EPIC-02, EPIC-05, EPIC-08 |

## Views and workflow

| View                 | Configuration                                                  |
| -------------------- | -------------------------------------------------------------- |
| Backlog              | Table grouped by Status, then sorted by priority and epic ID   |
| Implementation board | Board grouped by Status with epic filter                       |
| Release gates        | Table of launch-critical work with evidence links and blockers |

Use Backlog, Ready, In Progress, In Review, Blocked and Done. Use Priority, Epic and Target milestone as project fields where useful. Start with a foundation milestone, then core event engine, then participant experience and rehearsal. Move to Ready once dependencies, acceptance criteria and an owner are visible. Use the issue body for evidence and durable decisions. The [master checklist](20_MASTER_CHECKLIST.md) governs launch approval.

## Specification index

- [00 · Master Specification](00_MASTER_SPECIFICATION.md)
- [01 · Non Negotiable Rules](01_NON_NEGOTIABLE_RULES.md)
- [02 · System Architecture](02_SYSTEM_ARCHITECTURE.md)
- [03 · Threat Model](03_THREAT_MODEL.md)
- [04 · Mission System](04_MISSION_SYSTEM.md)
- [05 · Wave And Redaction](05_WAVE_AND_REDACTION.md)
- [06 · Challenge Progression](06_CHALLENGE_PROGRESSION.md)
- [07 · Authentication Onboarding](07_AUTHENTICATION_ONBOARDING.md)
- [08 · Interface Design](08_INTERFACE_DESIGN.md)
- [09 · Detective Room](09_DETECTIVE_ROOM.md)
- [10 · Visual Novel](10_VISUAL_NOVEL.md)
- [11 · Spy Phone](11_SPY_PHONE.md)
- [12 · Leaderboard](12_LEADERBOARD.md)
- [13 · Fair Play](13_FAIR_PLAY.md)
- [14 · Author Guidelines](14_AUTHOR_GUIDELINES.md)
- [15 · Asset Manifest](15_ASSET_MANIFEST.md)
- [16 · Admin Guide](16_ADMIN_GUIDE.md)
- [17 · Security Testing](17_SECURITY_TESTING.md)
- [18 · Deployment](18_DEPLOYMENT.md)
- [19 · Event Runbook](19_EVENT_RUNBOOK.md)
- [20 · Master Checklist](20_MASTER_CHECKLIST.md)
