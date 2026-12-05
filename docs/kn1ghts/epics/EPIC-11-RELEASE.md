# EPIC-11 release rehearsal

Decision: **No-go pending staging rehearsal and organizer approval.** Keep `KN1GHTS_ENABLED=false` in production. The release candidate is still under preparation.

## Verification evidence

| Area                                        | Evidence                                                                                                                                                                                                                                                                                                                                     | Release gate                                                                                                                                               |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Session, CSRF, role boundaries              | The server suite enumerates registered KN1GHTS APIs, protected native and Locked participant routes, and the staff, author, and service API groups. It verifies private cache headers and a stale staff session after password rotation.                                                                                                     | Review the remaining public/native routes and every authorized role and object transition on the candidate.                                                |
| Team, wave, progression, cache, and scoring | Existing entitlements, progression, resources, authors, Fair Play, and event closing tests cover synthetic team access, publication, withdrawal, and concurrent writes. Dossier, Phone, and Fair Play regressions check server-side content sanitization.                                                                                    | Run the complete MariaDB suite and verify the two player modes against the merged candidate.                                                               |
| Runner and ingress                          | The Locked workflow exercises example images, gateway grants, HTTPS, active streams, and private delivery on a disposable Compose stack. The production examples define separate management listeners and mutual TLS.                                                                                                                        | Rehearse on distinct, isolated staging platform and runner hosts using production-equivalent TLS and firewall policy.                                      |
| Restore and migration                       | MariaDB 10.11 rehearsal upgraded `kn_0008` through `kn_0010` with prior onboarding preferences and a native award intact. A separate database restored from a dump reproduced the cutoff snapshot, accepted solves, completion policy, outro state, and stop jobs. The app served matching native and immersive scores after retrying close. | Restore the candidate’s database, private stores, and matching keys together. Capture recovery time and verify grant revocation and runner reconciliation. |
| Load                                        | The 100-team MariaDB fixture ran its sequential assignment and submission exercise in 40.26 seconds. The full-stack workflow records a separate concurrent workload and container samples.                                                                                                                                                   | Run production-equivalent clients and challenge workloads at the organizer’s expected peak and an agreed headroom level.                                   |

## Measured single-host baseline

The disposable Linux Compose run used 100 pre-seeded teams and a 16-client limit for the 6.912-second mixed window. The run completed without a workflow error. Rates use the shared mixed-window duration. Provisioning latency includes queueing and polling until the instance became ready.

| Workflow                        | Completed | Completions/s |      p95 |
| ------------------------------- | --------: | ------------: | -------: |
| Native user registration        |         8 |         1.157 | 2,169 ms |
| Authenticated artifact download |        95 |        13.744 |   234 ms |
| Accepted submission             |        95 |        13.744 |   715 ms |
| Instance provisioning           |         4 |         0.579 | 5,355 ms |

Across the full smoke run, sampled peaks were 177% CPU and 230 MiB for CTFd, 34% and 110 MiB for MariaDB, 51% and 101 MiB for the worker, and 5% and 52 MiB for the runner service. Docker reports 100% CPU per fully occupied core. Sampling is too coarse to establish peaks for short-lived challenge containers. The separate three-instance startup sample reached 40.9 MiB aggregate memory and three processes. Registration and provision counts are small, and this run uses example images and one host.

[Linux workflow with container and latency artifacts](https://github.com/Kn1ghts-Org/ctfd-locked/actions/runs/47480648905)

## Configuration and permission review

- Record the candidate commit, image digests, migration head, host sizing, and available recovery image. Confirm the event window, final release set, freeze, rules revision, Fair Play reviewer assignments, retention, and approved challenge revisions.
- On the platform host, verify that database and Redis are private, only the platform and its background processes can access private stores and encryption keys, and the public ingress denies the service callback routes. Record the readiness, worker and watchdog state.
- On the runner host, verify that the management listener accepts only authorized platform peers with its management CA, client certificates, and service credentials. Confirm that the public gateway denies management routes and checks scoped grants. Verify isolated challenge network policy and enforce the catalog image digest, CPU, memory, process, lease, and concurrent-start limits.
- Check least privilege for authors, event staff, independent reviewers, and deployment operators. Confirm service credentials are scoped to their purpose and rotated, the management certificates are valid through the event, and backups with keys are available to the recovery operator.
- Verify alerts for write failures, elevated latency, queue age, runner capacity and restart failures, database/storage exhaustion, and scoring divergence. Exercise the on-call acknowledgement and escalation path.

## Rehearsal and recovery procedure

1. Use disposable staging with synthetic accounts, flags, assets, rules, and instances. Record topology, image digests, resource limits, workload mix, concurrency, sample duration, and starting data counts.
2. Run the Locked integration workflow. Its mixed workload records registration, authenticated download, accepted submission, and time to a running instance. Keep the latency, completion rate, errors, and container CPU, memory, I/O, and process samples. The Compose result is a single-host baseline. Repeat on approved two-host staging with the organizer’s realistic traffic mix and monitor queue wait, database connection pressure, resource throttling, and parity of accepted solves and scores. Obtain written latency, error, headroom, recovery-time, and recovery-point thresholds before evaluating capacity.
3. Quiesce writes for a matched backup according to the Locked recovery procedure. Preserve the database, private uploads and artifacts, key versions, runner catalog, and organizer config. Restore into an independent environment on the same revision with the same cutoff. Compare solve IDs and scores, active wave and mission revisions, final standings, pending work, and per-user state. Verify a private file with its authorized identity and regenerate a fixture assignment using the restored key. Revoke old grants, reconcile missing instances, then resume workers. Record elapsed recovery time and the last recovered write.
4. Rehearse rollback with writes paused. Restore the previous approved image only if it is compatible with the current schema and authoritative state. After committed closure, use a compatible image, forward fix, or the approved matched recovery procedure. Confirm score and state parity before reopening any traffic.
5. Keep the release gate closed until both developers complete the integrated demo, the organizer approves the immutable candidate and production configuration, all 55 stories have evidence, and every authorization, confidentiality, scoring, or recovery blocker has been resolved.

[Locked deployment, backup, and validation procedures](../../LOCKED.md) · [Security testing matrix](../17_SECURITY_TESTING.md) · [Event runbook](../19_EVENT_RUNBOOK.md)
