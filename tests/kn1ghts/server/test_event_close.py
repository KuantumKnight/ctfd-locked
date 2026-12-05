from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier, Event

import pytest

from CTFd.models import Awards, Solves, db
from CTFd.plugins.challenges import CTFdStandardChallenge
from CTFd.plugins.kn1ghts.jobs import process_close
from CTFd.plugins.kn1ghts.models import EventClosure, Mission, WavePublication
from CTFd.plugins.locked.models import Artifact, Assignment, Grant, Instance, Job
from CTFd.plugins.locked.worker import process_one
from tests.helpers import login_as_user
from tests.kn1ghts.server.test_completion import designate, result, seed_solves
from tests.kn1ghts.server.test_missions import challenge_ids, draft
from tests.kn1ghts.server.test_onboarding import API, mutate
from tests.kn1ghts.server.test_progression import submit
from tests.kn1ghts.server.test_waves import command

pytest_plugins = ["tests.kn1ghts.server.test_progression"]


def set_clock(app, monkeypatch):
    now = datetime.now(timezone.utc)
    cutoff = now.replace(microsecond=0) + timedelta(minutes=3)
    clock = [now]
    app.config["KN1GHTS_EVENT_END"] = cutoff
    monkeypatch.setattr("CTFd.plugins.kn1ghts.config.now_utc", lambda: clock[0])
    return clock, cutoff


def open_completion(app, client):
    staff = login_as_user(app, name="admin")
    with app.app_context():
        mission_id = Mission.query.filter_by(slug="case-one").one().id
    policy = result(designate(staff, 0, [(mission_id, 1)]))
    assert (
        result(client.get(API + "/completion"))["policy_version"] == policy["version"]
    )


def test_concurrent_last_stage_and_recoverable_close(progression, monkeypatch):
    app, ids, clients = progression
    player, mate = clients["one"], clients["mate"]
    clock, cutoff = set_clock(app, monkeypatch)
    open_completion(app, player)
    seed_solves(app, "one", ids[:-1])
    assert not result(player.get(API + "/completion"))["eligible"]

    def last_attempt(client, key):
        return submit(client, ids[-1], key, "synthetic-answer-4")

    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("mysql"):
        barrier = Barrier(2)

        def run(pair):
            barrier.wait(timeout=8)
            return last_attempt(*pair)

        with ThreadPoolExecutor(max_workers=2) as workers:
            attempts = list(
                workers.map(run, [(player, "last-one"), (mate, "last-two")])
            )
    else:
        attempts = [last_attempt(player, "last-one"), last_attempt(mate, "last-two")]
    assert sorted(result(reply)["status"] for reply in attempts) == [
        "already_solved",
        "correct",
    ]
    assert result(player.get(API + "/completion"))["eligible"]
    assert result(mate.get(API + "/completion"))["eligible"]

    with app.app_context():
        team_id = Solves.query.first().team_id
        issue = Assignment(
            team_id=team_id,
            challenge_id=ids[-1],
            revision=1,
            flag_cipher="synthetic",
            flag_digest="f" * 64,
            seed_cipher="synthetic",
        )
        db.session.add(issue)
        db.session.flush()
        instance = Instance(
            assignment_id=issue.id,
            team_id=team_id,
            challenge_id=ids[-1],
            status="starting",
            expires_at=cutoff.replace(tzinfo=None) + timedelta(hours=1),
        )
        artifact = Artifact(assignment_id=issue.id, status="generating")
        db.session.add_all([instance, artifact])
        db.session.flush()
        db.session.add(
            Awards(
                team_id=team_id,
                name="Later synthetic award",
                value=100,
                date=cutoff.replace(tzinfo=None) + timedelta(seconds=1),
            )
        )
        subject = Solves.query.first().user_id
        db.session.add_all(
            [
                Grant(
                    digest="e" * 64,
                    instance_id=instance.id,
                    generation=1,
                    user_id=subject,
                    team_id=team_id,
                    kind="session",
                    expires_at=instance.expires_at,
                ),
                Job(
                    kind="instance",
                    object_id=instance.id,
                    dedup_key=f"start:{instance.id}:1",
                    status="processing",
                    claim_token="synthetic",
                ),
                Job(
                    kind="artifact",
                    object_id=artifact.id,
                    dedup_key=f"artifact:{artifact.id}",
                ),
            ]
        )
        db.session.commit()

    staff = login_as_user(app, name="admin")
    with app.app_context():
        future_ids = challenge_ids()
    scheduled = result(
        mutate(staff, "/staff/missions", draft(future_ids, "pending-wave")), 201
    )
    result(
        command(
            staff,
            scheduled,
            "schedule",
            "pending-schedule",
            due_at=(cutoff - timedelta(minutes=1)).isoformat(),
        )
    )

    result(mutate(player, "/completion", {"action": "skip", "expected_version": 1}))
    clock[0] = cutoff
    denied = submit(player, ids[-1], "after-end", "synthetic-answer-4")
    assert denied.status_code == 403 and denied.json["error"]["code"] == "event_closed"
    native = player.post(
        "/api/v1/challenges/attempt",
        json={"challenge_id": ids[-1], "submission": "synthetic-answer-4"},
    )
    assert native.status_code == 403 and native.json["error"]["code"] == "event_closed"
    assert (
        result(app.test_client().get(API + "/bootstrap"))["event"]["close_status"]
        == "pending"
    )
    with app.app_context():
        assert process_close()
        db.session.remove()
        assert not process_close()
        assert EventClosure.query.one().cutoff == cutoff.replace(tzinfo=None)
        assert Job.query.filter_by(kind="stop").count() == 1
        assert Job.query.filter_by(status="cancelled").count() == 2
        assert WavePublication.query.one().status == "cancelled"
        assert Instance.query.one().generation == 2
        assert Grant.query.one().revoked and Artifact.query.one().status == "expired"
        assert Solves.query.count() == 5

        def unavailable(*args):
            raise RuntimeError("Synthetic runner unavailable")

        monkeypatch.setattr("CTFd.plugins.locked.worker.runner_call", unavailable)
        assert process_one(("stop",))
        stop = Job.query.filter_by(kind="stop").one()
        assert stop.status == "pending"
        stop.available_at = datetime.utcnow() - timedelta(seconds=1)
        db.session.commit()
        db.session.remove()
        monkeypatch.setattr("CTFd.plugins.locked.worker.runner_call", lambda *args: {})
        assert process_one(("stop",))
        assert Job.query.filter_by(kind="stop").one().status == "completed"
        assert Instance.query.one().status == "stopped"

    assert (
        result(app.test_client().get(API + "/bootstrap"))["event"]["close_status"]
        == "finalized"
    )
    standings = result(player.get(API + "/standings"))
    assert standings["state"] == "final" and standings["items"][0]["score"] == 50
    assert result(player.get("/api/v1/scoreboard"))[0]["score"] == 50
    released = next(
        wave
        for wave in result(staff.get(API + "/staff/waves"))["items"]
        if wave["status"] == "published"
    )
    released["wave_id"] = released["id"]
    assert command(staff, released, "withdraw", "late-withdraw").status_code == 409
    completion = result(player.get(API + "/completion"))
    assert completion["outro_state"] == "skipped"
    assert completion["eligible"]


@pytest.mark.parametrize("flush_before_cutoff", [True, False])
def test_closing_drains_inflight_attempts_at_authoritative_write(
    progression, monkeypatch, flush_before_cutoff
):
    app, ids, clients = progression
    if not app.config["SQLALCHEMY_DATABASE_URI"].startswith("mysql"):
        pytest.skip("Requires independent transactions and row locks.")
    player = clients["one"]
    clock, cutoff = set_clock(app, monkeypatch)
    seed_solves(app, "one", ids[:-1])
    started, release, close_started = Event(), Event(), Event()

    from CTFd.plugins.kn1ghts import progression as scoring

    def pause():
        started.set()
        assert release.wait(10)

    if flush_before_cutoff:
        finish = scoring.finish_attempt

        def delayed(result):
            pause()
            return finish(result)

        monkeypatch.setattr(scoring, "finish_attempt", delayed)
    else:
        verify = CTFdStandardChallenge.attempt

        def delayed(cls, challenge, request):
            pause()
            return verify(challenge, request)

        monkeypatch.setattr(CTFdStandardChallenge, "attempt", classmethod(delayed))

    def close():
        with app.app_context():
            close_started.set()
            return process_close()

    with ThreadPoolExecutor(max_workers=2) as workers:
        attempt = workers.submit(
            submit, player, ids[-1], "boundary-attempt", "synthetic-answer-4"
        )
        assert started.wait(10)
        clock[0] = cutoff
        closing = workers.submit(close)
        assert close_started.wait(10)
        assert not closing.done()
        release.set()
        reply = attempt.result(timeout=15)
        assert closing.result(timeout=15)
    if flush_before_cutoff:
        assert result(reply)["status"] == "correct"
    else:
        assert (
            reply.status_code == 403 and reply.json["error"]["code"] == "event_closed"
        )
    rows = result(player.get(API + "/standings"))["items"]
    assert rows[0]["score"] == (50 if flush_before_cutoff else 40)
