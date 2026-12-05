# CTFd Locked

This checkout preserves CTFd's history and is based on release **3.8.8**. The Locked plugin adds team-owned flags, personalized artifacts, private instances, explainable incidents, automatic temporary submission restrictions, webhook notifications, and a reviewed public Fair Play Record.

## Local platform

Use Python 3.11. The platform and runner require **separate Python environments**: upstream CTFd uses Pydantic 1, while the runner uses Pydantic 2.

```powershell
uv venv --python 3.11 .venv
uv pip install --python .venv/Scripts/python.exe -r requirements.txt -r requirements-locked.txt pytest==8.4.2
.venv/Scripts/python.exe scripts/locked_init.py
docker compose --env-file .env.locked -f compose.locked.yml up --build -d
```

Open `http://localhost:8000/setup`, create your administrator account, and select **Teams** mode. Configure registration, start/end times, and team sizes before opening the event. Explicit start/end dates enable membership freezing and post-event retention. The generated `.env.locked` is ignored by Git and Docker builds; back it up privately. The initialization script refuses to overwrite an existing file.

To run just Flask without Docker, use `.venv/Scripts/python.exe scripts/locked_serve.py` (or `.venv/bin/python` on Linux). SQLite is suitable for a local preview; production requires MariaDB for row-lock enforcement and Redis for upstream attempt accounting. In a separate terminal with the same environment keys, run `flask locked-worker` for personalized files; run `flask locked-watchdog` for independent notifications. The Compose setup runs both automatically.

## Development instances and TLS

The combined instance development profile requires a **Linux Docker engine with host networking**. On Windows use a Linux VM/WSL host or Docker Desktop with supported host networking enabled. It shares the local engine only for development; production uses a separate runner host.

The development platform bridge reserves `172.30.250.0/24`. Its management proxy binds only to that bridge's gateway address, with subnet access controls and service-token authentication. Change both Compose IPAM and `nginx.dev.conf` if this subnet overlaps your network. The runner receives only its service token and development switches, not the platform encryption/database keys.

```powershell
.venv/Scripts/python.exe scripts/locked_dev_cert.py
docker build -t ctfd-locked-web:dev -f examples/web/Dockerfile .
docker build -t ctfd-locked-tcp:dev -f examples/tcp/Dockerfile .
docker compose --env-file .env.locked -f compose.locked.yml --profile runner up --build -d
```

Trust `deploy/secrets/dev.crt` in your development browser, then use `https://localhost:8444`. Gateway hosts are `i<ID>.challenges.localhost:8443`; local wildcard DNS must resolve to loopback. Add local DNS/hosts entries for the actual instance names if your environment does not resolve `.localhost`. Certificates and private keys are ignored by Git and excluded from images.

For TCP, create a separate client environment:

```powershell
uv venv --python 3.11 .venv-runner
uv pip install --python .venv-runner/Scripts/python.exe -r runner/requirements.txt
.venv-runner/Scripts/python.exe -m runner.cli --platform https://localhost:8444 --gateway https://i1.challenges.localhost:8443 --instance 1 --ca deploy/secrets/dev.crt
```

The CLI prompts for a personal CTFd API token, keeps it in memory, and obtains a fresh one-time gateway ticket for each localhost connection. Connect challenge tools to `127.0.0.1:1337`. Use the instance ID and gateway displayed by your challenge page.

## Production: two hosts

Start from the [platform environment template](../.env.platform.example) and [runner environment template](../.env.runner.example): copy them to `.env.platform` and `.env.runner`, fill every blank value, and restrict each file to its host operator (`chmod 600`). Generate separate high-entropy database, session, digest and service secrets; `LOCKED_ENCRYPTION_KEY` must be a valid Fernet key. Set the same service token on both hosts. Keep keys and TLS files in the approved secret store. The sample hostnames use reserved example domains and must be replaced before deployment.

1. Run `deploy/compose.platform.yml` on the platform host with `.env.platform`. Run `deploy/compose.runner.yml` on a dedicated Linux host with `.env.runner`. Invoke Compose with `--env-file` pointing to the corresponding file.
2. Install host Nginx using the supplied `deploy/nginx.*.conf.example` configurations. Replace example hostnames/private addresses and certificate paths. Keep platform and challenge domains on separate registrable domains; use wildcard DNS/TLS for the challenge domain.
3. Management Nginx listeners bind only to private addresses and require client certificates. Firewall them to the two hosts. Public ingress denies management routes; application/runner ports bind only to loopback.
4. Set the same randomly generated `LOCKED_SERVICE_TOKEN` on both hosts. Set `LOCKED_CA`, `LOCKED_CLIENT_CERT`, and `LOCKED_CLIENT_KEY` to mounted management PKI files. Each certificate must have the appropriate hostname and client/server usage.
5. Only the platform gets `LOCKED_ENCRYPTION_KEY`, `LOCKED_DIGEST_KEY`, `SECRET_KEY`, and database credentials. The runner receives neither the encryption key nor database credentials. Disable `LOCKED_ALLOW_HTTP` and `LOCKED_ALLOW_LOCAL_IMAGES` in production.
6. Build, review, and push your challenge images. Replace local image tags in `runner/catalog.production.json` with immutable `image@sha256:...` references. Catalog names/protocols must match platform `LOCKED_TEMPLATES` configuration.

Platform environment additions:

```dotenv
LOCKED_RUNNER_URL=https://runner.internal:9443
LOCKED_GATEWAY_DOMAIN=challenges.example.net
LOCKED_GATEWAY_PORT=443
LOCKED_PLATFORM_PUBLIC_URL=https://ctf.example.org
LOCKED_CA=/etc/locked/tls/management-ca.crt
LOCKED_CLIENT_CERT=/etc/locked/tls/platform-client.crt
LOCKED_CLIENT_KEY=/etc/locked/tls/platform-client.key
LOCKED_WEBHOOK_HOSTS=hooks.slack.com,discord.com
```

Development and production Compose both default to Gunicorn `gevent` with Redis. The authenticated `/events` route flushes immediately through Nginx and uses the existing five-second heartbeat. With two single-threaded `gthread` workers, two long-lived streams can exhaust request capacity even when Redis and Nginx remain healthy. The manual **Locked integration** full-stack job runs six authenticated streams alongside ordinary API requests, tests Redis delivery, and reconnects after restarting the platform container. Override `WORKERS` per host sizing (for example, a 4-vCPU host may choose a higher worker count after load testing).

Runner environment additions:

```dotenv
LOCKED_PLATFORM_URL=https://platform.internal:9443
LOCKED_GATEWAY_DOMAIN=challenges.example.net
LOCKED_RUNNER_CAPACITY=20
LOCKED_CA=/etc/locked/tls/management-ca.crt
LOCKED_CLIENT_CERT=/etc/locked/tls/runner-client.crt
LOCKED_CLIENT_KEY=/etc/locked/tls/runner-client.key
```

Use production secret injection or private environment files with restricted OS permissions. Do not paste keys into logs, issues, or the admin interface. Runner catalog and environment changes require restarting the relevant service.

The platform image runs as UID 1001. Its artifact directory must be writable by UID 1001; initialize named-volume ownership before first launch. The runner is a trusted management service with Docker socket access on its dedicated host. Challenge containers have no socket mounts, run as UID 1001, drop all capabilities, use read-only roots/bounded temporary storage, and have internal per-instance networks. The public gateway proxies directly to each challenge container's private address on that internal network; challenge ports are not published on the runner host. Use VM-backed challenge isolation for workloads that require privileged access or stronger kernel separation; those are intentionally rejected by this runner.

## Authoring

Choose **locked** in Admin → Challenges → New. The manifest selects an approved generator and/or an approved instance template:

```json
{ "generator": "forensic-v1" }
```

```json
{
  "template": "web-example",
  "protocol": "web",
  "cpu": 0.5,
  "memory_mb": 256,
  "pids": 64
}
```

```json
{ "template": "tcp-example", "protocol": "tcp" }
```

Do not add shared static flags to Locked challenges; its validator accepts only the submitting team's current assignment. The flag exists inside generated content or the team's instance, never in challenge metadata. The provided examples each hide one base64-encoded flag among 100 evidence records; solve by decoding the records and finding the `CTF{...}` entry.

`locked_core.sdk.AssignmentInput` supplies assignment/team/challenge IDs, revision, seed, and flag. A reviewed generator returns a validated `ArtifactOutput` with one safe filename and at most 16 MiB of content. Register reviewed Python functions in `GENERATORS`; do not execute uploaded code. Generators execute in the trusted worker and must be reviewed, deterministic, bounded, and independent of participant input.

Version generator identifiers explicitly and publish a revision for changed behavior. Detailed API, placement, lifecycle, callback, and delivery contracts are in [CONTRACTS.md](CONTRACTS.md).

Instance templates inject `LOCKED_FLAG`, `LOCKED_SEED`, and a unique `LOCKED_PASSWORD`; no global flag-generation secret enters the container. The gateway supplies team access control. An author must place the flag along the intended solve path; simply changing a static challenge's validator cannot personalize its content.

Published manifests freeze after the first assignment. Edit descriptions/scoring normally. **Publish new revision** requires a separate explicit action, changes active assignments, revokes gateway grants, and stops old instances. Existing solves remain scored; old issued flags remain recognizable as evidence.

Optional `"milestone":"checkpoint_name"` enables missing-milestone review. Package `locked_core.sdk.emit_milestone` in the challenge and call it at that checkpoint. The runner reads only bounded `LOCKED_EVENT` identifier records from stdout and forwards them with generation-bound IDs. Challenge telemetry is explicitly **untrusted**, and can never automatically restrict a team.

## Monitoring and review

Admin → **Locked monitoring** contains incidents, supporting timelines, active restrictions, job failures/retries, decisions/appeals, webhook settings, and runner/worker health. The navigation badge refreshes every 15 seconds; the dashboard refreshes every 10 seconds.

- Every foreign flag is rejected; three distinct foreign flags submitted by any teammates across any challenges in ten minutes restrict submissions for ten minutes.
- Duplicate flags count once. Expiry/manual release uses both a timestamp and event boundary so old evidence cannot reapply a restriction, including at identical timestamps.
- Restrictions do not change scores, block downloads/instances, or consume challenge attempts for blocked requests.
- Repeated denied cross-team access and solve-time correlations create review alerts, never automatic restrictions. Timing defaults: three shared challenges, a 30-minute window, 60-second gaps.
- Direct matches establish transfer/exposure, not who deliberately shared. Each incident includes alternative explanations and linked evidence.

The independent `locked-watchdog` process alerts on missing/stale worker or runner heartbeats and can deliver notifications while the provisioning worker is down. Also monitor the public HTTP endpoint, database, Docker host, and watchdog process externally: a total platform/database outage cannot report through the unavailable platform itself.

Set external alert thresholds and owners for sustained write failures or latency, oldest queue age, runner capacity and restart failures, database connections and storage, private upload/artifact storage, and scoring divergence. Exercise acknowledgement and escalation in staging. The 100-team CI run is a single-host baseline; set production worker, database, storage and runner capacity only after measuring the organizer's expected peak workload plus agreed headroom.

Configure approved webhook hostnames through `LOCKED_WEBHOOK_HOSTS`, then set the HTTPS webhook URL in the admin dashboard. URLs are encrypted at rest. Delivery resolves only approved public destinations, pins the checked address while validating TLS/SNI, rejects redirects, retries failures, and supplies an idempotency key. Receivers should deduplicate that key; a remote success followed by a local crash can cause a retried delivery. Disabled notifications are marked skipped. No webhook is contacted until configured.

## Public Fair Play Record and appeals

Suspected incidents and automatic restrictions are never published automatically. An administrator must:

1. Review evidence and **Confirm violation**.
2. Record the violated competition rule, a factual public evidence summary, and the decision/penalty. This creates a private decision.
3. Explicitly **Publish on Fair Play Record**.

The record respects public account/challenge visibility, omits private identifiers, and rejects flags, addresses, credentials, and URLs from public text. Free text is sanitized and visibility-sensitive names are withheld. Publication describes the organizer's reviewed decision; it does not ban a team or modify scores.

Teams can appeal their own published decisions from `/fair-play`; appeals are private and the public entry becomes “Under appeal.” Organizers can uphold, correct, unpublish, or overturn. Overturned decisions disappear immediately and cannot be republished. Public responses use `Cache-Control: no-store`. Private before/after decision audits remain available in the timeline.

## Contracts and defaults

`/api/v1/locked` provides authenticated artifacts, instance lifecycle, restriction status, tickets, and own-team appeals. `/records` is read-only/public. `/admin/*` requires an administrator. Participant mutations retain CTFd CSRF protection; the CLI uses a CTFd personal API token. `/service/*` uses a dedicated service header behind private mTLS ingress and never a participant token.

Runner contract version 1: management instance PUT/PATCH/DELETE and health; callbacks use `/service/authorize` and `/service/events`. One-time two-minute tickets exchange into 30-minute, user/team/instance/generation-bound sessions. Every web request revalidates membership, competition state, expiry, and revocation; TCP connections revalidate every five seconds. Stops/resets/revisions revoke access, and runner tombstones reject stale provisioning commands.

Default quotas: two active instances per team, 30-minute renewable leases, 0.5 CPU, 256 MiB, 64 processes, and a runner capacity of 20 concurrent instances. Capacity queues starts; **100 teams does not imply 100 simultaneous heavy instances**. Measure image startup time/resource use before increasing capacity.

Default retention is 30 days after the configured competition end. Maintenance removes monitoring events, unreviewed incidents, grants, and generated artifacts and unpublishes records. Private decision/review audit and encrypted ownership assignments remain for appeals/backup. Adjust policy and retention for your event and publish it before registration.

## Backup and restore

Before upgrades, stop the worker/watchdog and prevent participant mutations. Back up MariaDB, the private artifact/upload volumes, runner state/catalog, and the external encryption/digest/session keys. Treat every backup as sensitive. Never place exported keys in the repository or CTFd's downloadable uploads.

Restore the database and files with their matching keys before opening access. Start the runner, then platform, worker, and watchdog. Revoke existing gateway grants after a restore and reconcile instance state; restart missing instances rather than adopting unverified containers. Restoring encrypted assignments without their key cannot regenerate the original flags. Keep key backups offline and versioned; key rotation requires an explicit decrypt/re-encrypt migration.

## Validation

```powershell
.venv/Scripts/python.exe -m pytest tests/locked tests/api/v1/test_challenges.py tests/api/v1/test_csrf.py -q
.venv-runner/Scripts/python.exe -m pytest tests_runner -q
```

Linux CI runs the platform tests against MariaDB, including concurrent submissions, and builds example images for real Docker isolation/solve checks. Set `LOCKED_DOCKER_TESTS=1` only on a dedicated Linux test runner to enable those checks locally. `tests/locked/test_load.py` exercises 100 teams' assignments, access events, and submissions. It measures platform transactions, not runner capacity or WAN latency.

The full-stack CI job boots disposable Compose services and runs `python scripts/locked_stack_smoke.py --teams 100`: real authentication, 100 unique solvable downloads, scoring, restrictions/release, background provisioning, HTTPS gateway access and cleanup. The script refuses any platform that has completed setup already; run it only against a fresh disposable development stack.

On a dedicated runner, use its separate Python environment to run `python -m scripts.locked_runner_benchmark --instances 3 --seconds 10` (set `LOCKED_ALLOW_LOCAL_IMAGES=1` only for reviewed local development images). It records actual startup time, peak aggregate memory/processes and CPU usage in `locked-load-report.json`, cleans up test instances, and never increases quotas. CI uploads a three-instance baseline. This measures idle/startup behavior; run representative solves and increase the sample up to 20 only when the host has capacity. Size the competition runner from measured workloads and queued-start latency.

No production deployment, external webhook, or public decision is created by the test suites. Production release requires successful Linux CI plus event-specific template/resource validation.
