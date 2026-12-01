import re
from datetime import datetime, timedelta, timezone

from flask import current_app
from sqlalchemy.exc import SQLAlchemyError

from CTFd.models import Challenges, Users, db
from CTFd.plugins.kn1ghts.missions import MissionConflict, text
from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    Mission,
    MissionRevision,
    Stage,
    Wave,
    WaveCommand,
    WavePublication,
)
from CTFd.plugins.kn1ghts.onboarding import lock_row


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def serialize_wave(wave):
    revision_id = (
        db.session.query(MissionRevision.id)
        .join(Mission, Mission.id == MissionRevision.mission_id)
        .filter(Mission.wave_id == wave.id)
        .order_by(Mission.id, MissionRevision.revision_no.desc())
        .limit(1)
        .scalar()
    )
    actions = {
        "draft": ["schedule", "publish"],
        "scheduled": ["cancel"]
        + (["publish"] if wave.due_at and wave.due_at <= now_utc() else []),
        "published": ["withdraw"],
    }
    return {
        "id": wave.id,
        "state": wave.status,
        "status": wave.status,
        "title": f"Wave {wave.id}",
        "active_revision_id": revision_id if wave.status != "withdrawn" else None,
        "allowed_actions": actions.get(wave.status, []),
        "version": wave.version,
        **{
            field: value.isoformat() + "Z" if value else None
            for field, value in (
                ("due_at", wave.due_at),
                ("published_at", wave.published_at),
                ("withdrawn_at", wave.withdrawn_at),
            )
        },
    }


def validate_command(data):
    action = data.get("action")
    key = data.get("command_key")
    version = data.get("expected_version")
    if (
        action not in ("schedule", "publish", "cancel", "withdraw")
        or not isinstance(key, str)
        or not re.fullmatch(r"[a-z0-9_-]{1,80}", key)
        or key.startswith("worker-")
        or type(version) is not int
        or version < 1
    ):
        raise ValueError("Invalid wave command.")
    reason = text(data.get("reason"), 500)
    due = data.get("due_at")
    if action == "schedule":
        if not isinstance(due, str) or len(due) > 35:
            raise ValueError("Scheduling requires an ISO timestamp with a UTC offset.")
        due = datetime.fromisoformat(due)
        if due.utcoffset() is None:
            raise ValueError("Scheduling requires a UTC offset.")
        due = due.astimezone(timezone.utc).replace(tzinfo=None)
    elif due is not None:
        raise ValueError("Only a schedule accepts due_at.")
    return action, key, version, reason, due


def publish(wave, now):
    missions = Mission.query.filter_by(wave_id=wave.id).with_for_update(read=True).all()
    if not missions:
        raise MissionConflict()
    seen = set()
    for mission in missions:
        revision = (
            MissionRevision.query.filter_by(mission_id=mission.id)
            .order_by(MissionRevision.revision_no.desc())
            .with_for_update()
            .first()
        )
        if revision is None or revision.published_at is not None:
            raise MissionConflict()
        stages = (
            Stage.query.filter_by(revision_id=revision.id).order_by(Stage.ordinal).all()
        )
        if len(stages) < 5 or [stage.ordinal for stage in stages] != list(
            range(1, len(stages) + 1)
        ):
            raise MissionConflict()
        ids = {stage.challenge_id for stage in stages}
        if (
            ids & seen
            or len(ids) != len(stages)
            or (
                Challenges.query.with_entities(Challenges.id)
                .filter(Challenges.id.in_(ids), Challenges.state == "visible")
                .with_for_update(read=True)
                .count()
                != len(ids)
            )
        ):
            raise MissionConflict()
        seen.update(ids)
        revision.published_at = now
        db.session.add_all(
            ActiveStage(
                challenge_id=stage.challenge_id, stage_id=stage.id, wave_id=wave.id
            )
            for stage in stages
        )
    wave.status, wave.published_at = "published", now


def withdraw(wave, now):
    from CTFd.plugins.locked import service
    from CTFd.plugins.locked.models import Grant, Instance

    ids = [stage.challenge_id for stage in ActiveStage.query.filter_by(wave_id=wave.id)]
    for instance in Instance.query.filter(
        Instance.challenge_id.in_(ids),
        Instance.status.in_(("queued", "starting", "running", "stopping", "failed")),
    ).with_for_update():
        instance.status = "stopping"
        instance.generation += 1
        Grant.query.filter_by(instance_id=instance.id).update({"revoked": True})
        service.enqueue(
            "stop",
            instance.id,
            f"wave-stop:{wave.id}:{instance.id}:{instance.generation}",
        )
    ActiveStage.query.filter_by(wave_id=wave.id).delete()
    wave.status, wave.withdrawn_at = "withdrawn", now


def apply_command(wave_id, actor_id, action, key, version, reason, due=None):
    lock_row(db.session, Wave.__table__, wave_id)
    wave = (
        Wave.query.filter_by(id=wave_id).populate_existing().with_for_update().first()
    )
    if wave is None:
        raise LookupError()
    previous = (
        WaveCommand.query.filter_by(wave_id=wave_id, command_key=key)
        .with_for_update()
        .first()
    )
    if previous is not None:
        if (
            previous.actor_id,
            previous.action,
            previous.expected_version,
            previous.reason,
            previous.due_at,
        ) != (actor_id, action, version, reason, due):
            raise MissionConflict()
        return previous.outcome
    if wave.version != version:
        raise MissionConflict()
    now = now_utc()
    if action == "schedule" and wave.status == "draft" and due > now:
        wave.status, wave.due_at, wave.scheduled_by = "scheduled", due, actor_id
        db.session.add(
            WavePublication(
                wave_id=wave.id, version=version + 1, due_at=due, retry_at=due
            )
        )
    elif action == "cancel" and wave.status == "scheduled":
        job = db.session.get(WavePublication, (wave_id, version))
        job.status = "cancelled"
        wave.status, wave.due_at, wave.scheduled_by = "draft", None, None
    elif action == "publish" and (
        wave.status == "draft" or (wave.status == "scheduled" and wave.due_at <= now)
    ):
        if wave.status == "scheduled":
            job = db.session.get(WavePublication, (wave_id, version))
            job.status = "done"
        publish(wave, now)
    elif action == "withdraw" and wave.status == "published":
        withdraw(wave, now)
    else:
        raise MissionConflict()
    wave.version += 1
    outcome = serialize_wave(wave)
    db.session.add(
        WaveCommand(
            wave_id=wave_id,
            command_key=key,
            actor_id=actor_id,
            action=action,
            expected_version=version,
            reason=reason,
            due_at=due,
            outcome=outcome,
        )
    )
    return outcome


def process_due():
    if not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return
    pending = (
        WavePublication.query.filter_by(status="pending")
        .filter(WavePublication.retry_at <= now_utc())
        .order_by(WavePublication.retry_at)
        .limit(20)
        .all()
    )
    candidates = [(item.wave_id, item.version) for item in pending]
    db.session.rollback()
    for wave_id, version in candidates:
        try:
            lock_row(db.session, Wave.__table__, wave_id)
            wave = Wave.query.filter_by(id=wave_id).with_for_update().first()
            job = (
                WavePublication.query.filter_by(wave_id=wave_id, version=version)
                .with_for_update()
                .first()
            )
            if (
                job.status == "pending"
                and wave.version == version
                and job.retry_at <= now_utc()
            ):
                actor = Users.query.filter_by(
                    id=wave.scheduled_by, type="admin", banned=False
                ).first()
                if actor is None:
                    raise MissionConflict()
                apply_command(
                    wave_id,
                    actor.id,
                    "publish",
                    f"worker-{version}",
                    version,
                    "Scheduled publication.",
                )
            db.session.commit()
        except (MissionConflict, SQLAlchemyError):
            db.session.rollback()
            lock_row(db.session, Wave.__table__, wave_id)
            job = (
                WavePublication.query.filter_by(wave_id=wave_id, version=version)
                .with_for_update()
                .first()
            )
            if job.status == "pending":
                job.failures += 1
                job.retry_at = now_utc() + timedelta(
                    seconds=min(300, 2 ** min(job.failures, 8))
                )
            db.session.commit()
            current_app.logger.warning(
                "KN1GHTS wave %s publication failed; retry scheduled", wave_id
            )
