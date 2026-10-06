# Implementation validation

Validated locally on Windows with Python 3.11.15 on 6 October 2026. Base: CTFd tag `3.8.8`, commit `b4a2b31`, with upstream history and license preserved. Work is on `locked-platform`; no production deployment or push was performed.

| Check                                                             | Result                                                                                                                                                       |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Locked plugin tests                                               | 46 passed, 1 skipped                                                                                                                                         |
| Upstream challenge and CSRF API regression tests                  | 64 passed                                                                                                                                                    |
| Separate runner tests                                             | 10 passed, 1 skipped                                                                                                                                         |
| Restriction regressions after microsecond timestamp configuration | 13 passed, MariaDB concurrency check skipped locally                                                                                                         |
| Python compilation, pinned Ruff and Black, import ordering        | Passed                                                                                                                                                       |
| Development Compose with runner profile                           | Configuration validated                                                                                                                                      |
| Production platform/runner Compose                                | Structure validated without deployment secrets                                                                                                               |
| Linux CI YAML                                                     | Parsed; platform, runner and full-stack jobs present                                                                                                         |
| Live local browser                                                | Public navigation/empty record, team resources/download link and administrator monitoring controls verified                                                  |
| HTTP smoke helpers                                                | Setup nonce parsing, login, team/user creation, membership assignment, challenge creation and artifact request verified against disposable local HTTP server |

The local Docker engine did not respond, so real Docker provisioning/isolation, the complete Compose smoke run, actual runner resource measurements and MariaDB concurrency were **not executed locally**. The two skipped tests are intentionally gated on those runtimes.

Linux CI runs MariaDB concurrency, real Docker web/TCP example solutions and cross-network isolation, a resource benchmark, and a disposable 100-team full-stack smoke test with concurrent score submissions. These jobs must pass before release. CI has been supplied but has not run in this checkout; no measured capacity figure is claimed.

The resource benchmark reports startup/idle CPU, memory and process use; production capacity additionally requires representative event-specific solve workloads and queued-start latency measurements. Twenty active instances is a configured default, not a verified capacity promise for arbitrary images.

The browser used a seeded operational alert and test accounts in an in-memory database. It did not identify actual cheating, publish decisions, contact a webhook, or alter a real competition. The temporary test server was stopped after verification. Local environment keys/certificates and the verification screenshot are ignored by Git.
