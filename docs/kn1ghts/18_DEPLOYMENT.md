# Deployment

## Environments

Define local, staging and production config separately. Pin CTFd and dependencies to verified versions. Keep runtime secrets in approved secret storage with separate credentials by environment. Keep public assets and private content in distinct delivery paths. Staging uses synthetic event material.

## Release process

1. Identify the immutable build, migration versions, operator and rollback target.
2. Validate startup, migrations and compatibility in staging. Rehearse new role and release rules with synthetic teams.
3. Back up database and private asset metadata. Verify backup recency and ability to restore.
4. Deploy using the event-approved window. Check readiness, authorization, scheduled jobs and private file policy.
5. Compare a synthetic solve with the expected score and progress in both interfaces. Record the deployment revision and evidence.

## Recovery and monitoring

Define recovery objectives with event owners. Monitor error rates, write latency, scheduler lag, queue health, score divergence and storage failures. Prefer a compatible application rollback when data can be retained. For irreversible migrations, use the rehearsed recovery or forward-fix strategy and reconcile all writes since backup.

## Existing development and production baseline

Use `compose.locked.yml` for local development and the separate platform and runner Compose configurations for production. The repository documents separate Python environments for the platform and runner. Retain the existing management TLS boundary and keep platform database and encryption credentials on the platform. Rehearse wave publishing on the same database engine used in production so transaction and locking behavior is representative.
