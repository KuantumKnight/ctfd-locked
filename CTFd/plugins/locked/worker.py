"""Database outbox worker. Run with `flask locked-worker` on the platform host."""
import json
import os
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path

import certifi
import requests
import urllib3
from flask import current_app

from CTFd.models import db
from CTFd.utils import get_config
from locked_core.sdk import GENERATORS, AssignmentInput
from locked_core.security import public_destination

from . import service
from .models import (
    Artifact,
    Assignment,
    Decision,
    Event,
    Grant,
    Incident,
    Instance,
    Job,
    State,
    utcnow,
)


class Deferred(Exception):
    pass


def runner_call(method, path, data=None):
    url = os.environ.get("LOCKED_RUNNER_URL", "")
    if not url or (
        not url.startswith("https://") and os.environ.get("LOCKED_ALLOW_HTTP") != "1"
    ):
        raise RuntimeError("Configure the authenticated HTTPS runner URL")
    token = os.environ.get("LOCKED_SERVICE_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("Service token is missing")
    session = requests.Session()
    session.trust_env = False
    cert = None
    if os.environ.get("LOCKED_CLIENT_CERT"):
        cert = (os.environ["LOCKED_CLIENT_CERT"], os.environ["LOCKED_CLIENT_KEY"])
    response = session.request(
        method,
        url.rstrip("/") + path,
        json=data,
        headers={"Authorization": "Bearer " + token},
        timeout=(5, 45),
        verify=os.environ.get("LOCKED_CA", True),
        cert=cert,
        allow_redirects=False,
    )
    if response.status_code == 429:
        raise Deferred("Runner is at capacity")
    response.raise_for_status()
    return response.json()


def generate_artifact(artifact_id):
    row = Artifact.query.get(artifact_id)
    if not row or row.status == "ready":
        return
    issued = Assignment.query.get(row.assignment_id)
    challenge = service.assignment_challenge(issued)
    db.session.refresh(row, with_for_update=True)
    if row.status not in ("queued", "generating"):
        return
    if not challenge or not challenge.manifest.get("generator"):
        row.status, row.error = "failed", "This artifact is no longer available"
        db.session.commit()
        return
    generator = GENERATORS[challenge.manifest["generator"]]
    assignment = AssignmentInput(
        issued.id,
        issued.team_id,
        issued.challenge_id,
        issued.revision,
        service.vault().decrypt(issued.seed_cipher),
        service.vault().decrypt(issued.flag_cipher),
    )
    row.status = "generating"
    db.session.commit()
    generated = generator(assignment).validate()
    root = Path(
        os.environ.get("LOCKED_ARTIFACT_ROOT", ".data/locked/artifacts")
    ).resolve()
    root.mkdir(parents=True, exist_ok=True)
    name = f"{artifact_id}.bin"
    temporary = root / (name + "." + secrets.token_hex(8) + ".partial")
    try:
        temporary.write_bytes(generated.content)
        challenge = service.assignment_challenge(issued)
        db.session.refresh(row, with_for_update=True)
        if row.status != "generating":
            return
        if not challenge:
            row.status, row.error = "failed", "This artifact is no longer available"
            db.session.commit()
            return
        temporary.replace(root / name)
        row.location, row.filename, row.content_type = (
            name,
            generated.filename,
            generated.content_type,
        )
        row.status, row.error = "ready", None
        service.event(
            "artifact.ready",
            assignment.team_id,
            assignment.challenge_id,
            details={"artifact_id": artifact_id},
        )
        db.session.commit()
    finally:
        temporary.unlink(missing_ok=True)


def lock_instance(instance_id):
    return (
        Instance.query.filter_by(id=instance_id)
        .populate_existing()
        .with_for_update()
        .first()
    )


def queue_stop(row, reason):
    row.status = "stopping"
    row.generation += 1
    row.updated_at = utcnow()
    Grant.query.filter_by(instance_id=row.id).update({"revoked": True})
    service.enqueue("stop", row.id, f"{reason}:{row.id}:{row.generation}")


def provision(instance_id, generation):
    row = Instance.query.get(instance_id)
    if not row:
        return
    issued = Assignment.query.get(row.assignment_id)
    challenge = service.assignment_challenge(issued)
    row = lock_instance(instance_id)
    if (
        not row
        or row.generation != generation
        or row.status not in ("queued", "starting")
    ):
        return
    if (
        not challenge
        or row.expires_at <= utcnow()
        or not challenge.manifest.get("template")
    ):
        queue_stop(row, "ineligible-start")
        db.session.commit()
        return
    manifest = challenge.manifest
    spec = {
        "version": 1,
        "generation": generation,
        "template": manifest["template"],
        "flag": service.vault().decrypt(issued.flag_cipher),
        "seed": service.vault().decrypt(issued.seed_cipher),
        "expires_at": row.expires_at.isoformat() + "Z",
        "cpu": manifest.get("cpu", 0.5),
        "memory_mb": manifest.get("memory_mb", 256),
        "pids": manifest.get("pids", 64),
    }
    row.status, row.updated_at = "starting", utcnow()
    db.session.commit()
    result = runner_call("PUT", f"/manage/v1/instances/{instance_id}", spec)
    challenge = service.assignment_challenge(issued)
    row = lock_instance(instance_id)
    if row and row.generation == generation and row.status == "starting":
        if not challenge or row.expires_at <= utcnow():
            queue_stop(row, "ineligible-start")
        else:
            row.status, row.error, row.updated_at = result["status"], None, utcnow()
            service.event(
                "instance.running",
                row.team_id,
                row.challenge_id,
                instance_id=row.id,
                details={"generation": generation},
            )
        db.session.commit()


def stop_instance(instance_id, generation):
    row = lock_instance(instance_id)
    if not row or row.generation != generation or row.status != "stopping":
        return
    db.session.commit()
    runner_call(
        "DELETE", f"/manage/v1/instances/{instance_id}", {"generation": generation}
    )
    row = lock_instance(instance_id)
    if row and row.generation == generation and row.status == "stopping":
        row.status = "expired" if row.expires_at <= utcnow() else "stopped"
        row.updated_at = utcnow()
        db.session.commit()


def extend_instance(instance_id, generation):
    row = Instance.query.get(instance_id)
    if not row:
        return
    challenge = service.assignment_challenge(Assignment.query.get(row.assignment_id))
    row = lock_instance(instance_id)
    if not row or row.status != "running" or row.generation != generation:
        return
    if not challenge or row.expires_at <= utcnow():
        queue_stop(row, "ineligible-extend")
        db.session.commit()
        return
    spec = {"generation": generation, "expires_at": row.expires_at.isoformat() + "Z"}
    db.session.commit()
    runner_call("PATCH", f"/manage/v1/instances/{instance_id}", spec)


def webhook(job):
    settings = State.query.get("settings")
    if not settings or not settings.value.get("webhook_cipher"):
        return "skipped"
    if job.kind == "webhook":
        item = Incident.query.get(job.object_id)
        if not item:
            return "skipped"
        body = {
            "version": 1,
            "incident_id": item.id,
            "team_id": item.team_id,
            "owner_team_id": item.owner_team_id,
            "challenge_id": item.challenge_id,
            "severity": item.severity,
            "confidence": item.confidence,
            "explanation": item.explanation,
            "alternative": item.alternative,
        }
    else:
        item = Event.query.get(job.object_id)
        if not item:
            return "skipped"
        body = {
            "version": 1,
            "event_id": item.id,
            "team_id": item.team_id,
            "kind": item.kind,
            "details": item.details,
        }
    body["dashboard"] = (
        os.environ.get("LOCKED_PLATFORM_PUBLIC_URL", "").rstrip("/") + "/admin/locked"
    )
    text = json.dumps(body, ensure_ascii=False)
    format_name = settings.value.get("webhook_format", "generic")
    wire = (
        {"text": text}
        if format_name == "slack"
        else ({"content": text[:1900]} if format_name == "discord" else body)
    )
    parsed, address = public_destination(
        service.vault().decrypt(settings.value["webhook_cipher"]),
        os.environ.get("LOCKED_WEBHOOK_HOSTS", "").split(","),
    )
    # Pin the validated DNS address while preserving TLS hostname verification and SNI.
    pool = urllib3.HTTPSConnectionPool(
        address,
        443,
        server_hostname=parsed.hostname,
        assert_hostname=parsed.hostname,
        cert_reqs="CERT_REQUIRED",
        ca_certs=certifi.where(),
        timeout=urllib3.Timeout(connect=5, read=10),
    )
    try:
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        response = pool.request(
            "POST",
            path,
            body=json.dumps(wire).encode(),
            headers={
                "Host": parsed.hostname,
                "Content-Type": "application/json",
                "Idempotency-Key": job.dedup_key,
            },
            redirect=False,
            retries=False,
        )
        if not 200 <= response.status < 300:
            raise RuntimeError("Webhook delivery rejected")
    finally:
        pool.close()
    return "completed"


def claim_job(kinds=None):
    now = utcnow()
    stale = (
        Job.query.filter(
            Job.status == "processing", Job.claimed_at < now - timedelta(minutes=5)
        )
        .with_for_update(skip_locked=db.engine.dialect.name != "sqlite")
        .all()
    )
    for row in stale:
        row.status, row.available_at = "pending", now
    db.session.flush()
    query = Job.query.filter(Job.status == "pending", Job.available_at <= now)
    if kinds:
        query = query.filter(Job.kind.in_(kinds))
    row = (
        query.order_by(Job.id)
        .with_for_update(skip_locked=db.engine.dialect.name != "sqlite")
        .first()
    )
    if not row:
        db.session.commit()
        return None
    row.status, row.claimed_at, row.claim_token = (
        "processing",
        now,
        secrets.token_hex(16),
    )
    row.attempts += 1
    job_id, token = row.id, row.claim_token
    db.session.commit()
    return job_id, token


def process_one(kinds=None):
    claimed = claim_job(kinds)
    if not claimed:
        return False
    job_id, token = claimed
    job = Job.query.get(job_id)
    try:
        status = "completed"
        if job.kind == "artifact":
            generate_artifact(job.object_id)
        elif job.kind in ("instance", "stop", "extend"):
            parts = job.dedup_key.split(":")
            if job.kind == "instance":
                provision(job.object_id, int(parts[-1]))
            elif job.kind == "stop":
                stop_instance(job.object_id, int(parts[-1]))
            elif len(parts) == 4:
                extend_instance(job.object_id, int(parts[-2]))
        elif job.kind in ("webhook", "event_webhook"):
            status = webhook(job)
        else:
            raise ValueError("Unknown job kind")
        db.session.rollback()
        job = Job.query.filter_by(id=job_id).populate_existing().with_for_update().one()
        if job.claim_token == token:
            job.status, job.error = status, None
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        job = Job.query.filter_by(id=job_id).populate_existing().with_for_update().one()
        if job.claim_token != token:
            db.session.rollback()
            return True
        job.error = (
            f"{type(exc).__name__}: operation failed (sensitive details suppressed)"
        )
        job.status = (
            "pending"
            if isinstance(exc, Deferred) or job.attempts < 5 or job.kind == "stop"
            else "failed"
        )
        if isinstance(exc, Deferred):
            job.attempts -= 1
        job.available_at = utcnow() + timedelta(
            seconds=min(300, 2 ** min(job.attempts, 8))
        )
        if job.status == "failed" or (job.kind == "stop" and job.attempts == 5):
            if job.kind == "artifact":
                row = (
                    Artifact.query.filter_by(id=job.object_id).with_for_update().first()
                )
                if row and row.status == "generating":
                    row.status, row.error = (
                        "failed",
                        "Generation failed; retry or contact an organizer",
                    )
            if job.kind == "instance":
                row = lock_instance(job.object_id)
                if (
                    row
                    and row.status == "starting"
                    and row.generation == int(job.dedup_key.rsplit(":", 1)[1])
                ):
                    queue_stop(row, "failed-start")
                    row.error = "Provisioning failed; retry or contact an organizer"
            if job.kind not in ("webhook", "event_webhook"):
                service.incident(
                    "operational_failure",
                    0,
                    None,
                    f"Background {job.kind} job {job.id} failed after retries.",
                    "Check runner availability, template configuration, storage, and worker health.",
                    [],
                    "high",
                    "direct_observation",
                    key=f"job-failed:{job.id}",
                )
        db.session.commit()
    return True


def maintenance():
    from CTFd.plugins.kn1ghts.jobs import process_close
    from CTFd.plugins.kn1ghts.standings import current_snapshot, enabled
    from CTFd.plugins.kn1ghts.waves import process_due

    process_close()
    process_due()
    if enabled():
        current_snapshot()
    now = utcnow()
    heartbeat = State.query.get("worker_heartbeat")
    if not heartbeat:
        heartbeat = State(key="worker_heartbeat", value={})
        db.session.add(heartbeat)
    heartbeat.value = {"at": now.isoformat() + "Z"}
    for row in (
        Instance.query.filter(
            Instance.status.in_(("queued", "starting", "running")),
            Instance.expires_at <= now,
        )
        .with_for_update()
        .all()
    ):
        queue_stop(row, "expire")
        service.event(
            "instance.expired", row.team_id, row.challenge_id, instance_id=row.id
        )
    db.session.commit()
    # Reconcile live instances; calls are bounded and service failure becomes an operational alert.
    try:
        expected = dict(
            db.session.query(Instance.id, Instance.generation)
            .filter_by(status="running")
            .all()
        )
        db.session.commit()
        observed = runner_call("GET", "/manage/v1/health")
        runner_state = State.query.get("runner_heartbeat")
        if not runner_state:
            runner_state = State(key="runner_heartbeat", value={})
            db.session.add(runner_state)
        runner_state.value = {
            "at": now.isoformat() + "Z",
            "capacity": observed.get("capacity"),
        }
        running = {x["id"]: x for x in observed.get("instances", [])}
        for instance_id, generation in expected.items():
            remote = running.get(instance_id)
            if remote and remote["generation"] == generation:
                continue
            row = lock_instance(instance_id)
            if row and row.generation == generation and row.status == "running":
                row.status, row.error = "failed", "Instance disappeared; restart it"
                Grant.query.filter_by(instance_id=row.id).update({"revoked": True})
        db.session.commit()
    except Exception:
        db.session.rollback()
        service.incident(
            "runner_unavailable",
            0,
            None,
            "The platform could not reach the challenge runner.",
            "Check the management network, service credentials, certificates, and runner process.",
            [],
            "high",
            "direct_observation",
            key="runner-offline:" + now.strftime("%Y%m%d%H"),
        )
        db.session.commit()
    end = get_config("end")
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.config import event_window

        _, cutoff, _ = event_window()
        if cutoff is not None:
            end = cutoff.timestamp()
    if end and now > datetime.utcfromtimestamp(int(end)) + timedelta(
        days=service.setting("retention_days", 30)
    ):
        # Keep flag ownership and private decision audit; remove monitoring/public data and artifact contents.
        Decision.query.update({"published": False})
        Grant.query.delete()
        decision_incidents = [d.incident_id for d in Decision.query.all()]
        Incident.query.filter(~Incident.id.in_(decision_incidents)).delete(
            synchronize_session=False
        )
        for item in Incident.query.all():
            item.event_id, item.evidence = None, []
        Event.query.filter(
            ~Event.kind.like("decision.%"),
            ~Event.kind.like("incident.%"),
            ~Event.kind.like("standings.%"),
            ~Event.kind.like("membership.%"),
            ~Event.kind.like("settings.%"),
            ~Event.kind.like("job.%"),
        ).delete(synchronize_session=False)
        root = Path(
            os.environ.get("LOCKED_ARTIFACT_ROOT", ".data/locked/artifacts")
        ).resolve()
        for row in Artifact.query.all():
            if row.location:
                path = (root / row.location).resolve()
                if path.is_relative_to(root):
                    path.unlink(missing_ok=True)
            row.location, row.status = None, "expired"
        db.session.commit()


def run():
    last_maintenance = 0
    while True:
        if time.monotonic() - last_maintenance > 30:
            maintenance()
            last_maintenance = time.monotonic()
        if not process_one():
            time.sleep(1)
        db.session.remove()
