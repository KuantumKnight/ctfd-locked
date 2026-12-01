from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    MissionRevision,
    WaveCommand,
    WavePublication,
)
from CTFd.plugins.kn1ghts.waves import process_due
from tests.helpers import login_as_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import mutate


def command(client, wave, action, key, **extra):
    return mutate(
        client,
        f"/staff/waves/{wave['wave_id']}/command",
        {
            "action": action,
            "expected_version": wave["version"],
            "command_key": key,
            "reason": "Synthetic operation.",
            **extra,
        },
    )


def test_worker_recovery_and_duplicate_publication(event_app, monkeypatch):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    wave = mutate(staff, "/staff/missions", draft(ids)).json["data"]
    clock = datetime(2026, 12, 27, 3, 30)
    monkeypatch.setattr("CTFd.plugins.kn1ghts.waves.now_utc", lambda: clock)
    due = (clock + timedelta(minutes=1)).isoformat() + "Z"
    scheduled = command(staff, wave, "schedule", "schedule", due_at=due)
    assert scheduled.status_code == 200
    assert (
        command(staff, wave, "schedule", "schedule", due_at=due).json == scheduled.json
    )
    assert command(staff, wave, "withdraw", "stale").status_code == 409
    wave["version"] = scheduled.json["data"]["version"]
    assert command(staff, wave, "publish", "early").status_code == 409
    with app.app_context():
        process_due()
        assert ActiveStage.query.count() == 0

    clock += timedelta(minutes=1)

    def worker(_):
        with app.app_context():
            process_due()

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        worker(0)
        worker(1)
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(worker, range(2)))

    with app.app_context():
        assert ActiveStage.query.count() == 5
        assert WaveCommand.query.filter_by(action="publish").count() == 1
        assert WavePublication.query.one().status == "done"


def test_conflict_rolls_back_and_cancel_keeps_draft(event_app):
    app, ids = event_app
    staff = login_as_user(app, name="admin")
    first = mutate(staff, "/staff/missions", draft(ids)).json["data"]
    second = mutate(staff, "/staff/missions", draft(ids, "other-case")).json["data"]
    assert command(staff, first, "publish", "first").status_code == 200
    assert command(staff, second, "publish", "second").status_code == 409
    with app.app_context():
        assert (
            MissionRevision.query.filter(
                MissionRevision.published_at.is_not(None)
            ).count()
            == 1
        )
        assert ActiveStage.query.count() == 5
        assert WaveCommand.query.count() == 1
    due = (datetime.utcnow() + timedelta(hours=1)).isoformat() + "Z"
    scheduled = command(staff, second, "schedule", "schedule", due_at=due)
    second["version"] = scheduled.json["data"]["version"]
    cancelled = command(staff, second, "cancel", "cancel")
    assert cancelled.json["data"]["state"] == "draft"
    assert command(staff, second, "publish", "old").status_code == 409


def test_failed_worker_publication_retries_after_rollback(event_app, monkeypatch):
    from CTFd.plugins.kn1ghts import waves
    from CTFd.plugins.kn1ghts.missions import MissionConflict

    app, ids = event_app
    staff = login_as_user(app, name="admin")
    wave = mutate(staff, "/staff/missions", draft(ids)).json["data"]
    clock = datetime(2026, 12, 27, 3, 30)
    monkeypatch.setattr(waves, "now_utc", lambda: clock)
    due = clock + timedelta(seconds=2)
    assert (
        command(
            staff, wave, "schedule", "schedule", due_at=due.isoformat() + "Z"
        ).status_code
        == 200
    )

    def fail_after_publication(wave, now):
        original(wave, now)
        raise MissionConflict()

    original = waves.publish
    monkeypatch.setattr(waves, "publish", fail_after_publication)
    clock = due
    with app.app_context():
        process_due()
        job = WavePublication.query.one()
        assert job.status == "pending" and job.failures == 1
        assert ActiveStage.query.count() == 0
        assert MissionRevision.query.one().published_at is None
        clock = job.retry_at

    monkeypatch.setattr(waves, "publish", original)
    with app.app_context():
        process_due()
        assert WavePublication.query.one().status == "done"
        assert WaveCommand.query.filter_by(action="publish").count() == 1
        assert ActiveStage.query.count() == 5
