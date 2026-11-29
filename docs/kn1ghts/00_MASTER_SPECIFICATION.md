# Master specification

## Product and audience

KN1GHTS is a mission-driven CTF built on CTFd. Participants authenticate, complete onboarding, enter a detective room or its compact counterpart, read released mission dossiers, solve challenges in order, and track event announcements and standings. Authors assemble content and preview it. Staff control publication, adjudicate Fair Play cases and run the event.

## End-to-end flow

1. An approved participant signs in and joins the event's configured scoring identity.
2. Onboarding acknowledges the active rules revision and establishes a preferred interface.
3. The participant opens a released mission, reads the current dossier, and attempts its first eligible challenge.
4. An accepted solve records one score contribution and exposes the next eligible stage when its wave is published.
5. A participant can switch interface modes, resume after a refresh, and read authorized messages without changing progress.
6. Completion exposes the configured outro when its release condition is met. The public leaderboard follows the event's freeze policy.

## Authority and precedence

Server-side authorization and the release state are authoritative for all player-facing data. CTFd remains the scoring system of record unless EPIC-01 documents an approved integration change. Narrative state is a presentation concern. The rules document governs core invariants when descriptions conflict. Each epic carries implementation and evidence tasks.

## Scope and launch gates

Launch requires successful authorization tests, both interfaces supporting the complete solve flow, a staff rehearsal, a restore drill and sign-off on the event policy. Deployments, release schedules, actual challenge content and staff assignments require event-specific inputs. This pack describes proposed target behavior. Repository version, existing routes, data model, deployment environment and GitHub permissions still require verification.

## Decisions to record

Record CTFd version, team/user mode, registration policy, event and freeze timestamps, score tie-breaks, desired privacy/retention settings, infrastructure limits and incident contacts. Each decision needs an accountable owner, resolution date and tracking issue before its dependent work moves to Ready. Defaults in this pack are proposed for implementation planning.

## Verified repository baseline

The source baseline is `Kn1ghts-Org/ctfd-locked` on `locked-platform` at `c6c71980f9c0b2cc422ac121460819cfd421f29e`. The fork uses CTFd 3.8.8 and documents Teams mode as the Locked installation baseline. Participant progression for Locked challenges must therefore preserve team-owned flag assignments, personalized downloads, private instances and the existing Fair Play Record. The KN1GHTS features described here are proposed implementation work.

Start with the existing [Locked guide](../LOCKED.md), [service contracts](../CONTRACTS.md) and [implementation validation notes](../VALIDATION.md). Run the regression suite in the deployed database configuration before promoting the new event rules.
