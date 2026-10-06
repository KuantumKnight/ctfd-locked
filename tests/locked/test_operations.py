from datetime import timedelta
from unittest.mock import patch

from CTFd.models import Submissions, Users, db
from CTFd.plugins.locked.models import (
    Artifact,
    Assignment,
    Event,
    Incident,
    Instance,
    Job,
    LockedChallenge,
    State,
    utcnow,
)
from CTFd.plugins.locked.watchdog import inspect_health
from CTFd.plugins.locked.worker import (
    Deferred,
    generate_artifact,
    maintenance,
    process_one,
)
from CTFd.utils import set_config

from .conftest import issued_flag


def running_instance(d, index=0):
    with d["app"].app_context():
        challenge = LockedChallenge.query.get(d["challenges"][index])
        challenge.manifest = {
            "template": "web-example",
            "protocol": "web",
            "milestone": "decoded",
        }
        db.session.commit()
    row = (
        d["alpha"]
        .post(f"/api/v1/locked/challenges/{d['challenges'][index]}/instance", json={})
        .json["data"]
    )
    with d["app"].app_context():
        Instance.query.get(row["id"]).status = "running"
        db.session.commit()
    return row["id"]


def test_callback_deduplication_and_gateway_policy_changes(competition):
    d = competition
    instance_id = running_instance(d)
    client = d["app"].test_client()
    headers = {"X-Locked-Service-Token": "service-test-" * 5}
    event = {
        "event_id": "milestone-one",
        "kind": "milestone",
        "name": "decoded",
        "instance_id": instance_id,
        "generation": 1,
    }
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/locked/service/events", headers=headers, json=event
            ).status_code
            == 200
        )
    with d["app"].app_context():
        assert Event.query.filter_by(kind="challenge.milestone").count() == 1
        assert (
            Event.query.filter_by(kind="challenge.milestone").one().source
            == "challenge_untrusted"
        )
    event["generation"] = 2
    assert (
        client.post(
            "/api/v1/locked/service/events", headers=headers, json=event
        ).status_code
        == 409
    )
    event["generation"], event["name"] = 1, "CTF{not-safe-telemetry}"
    assert (
        client.post(
            "/api/v1/locked/service/events", headers=headers, json=event
        ).status_code
        == 400
    )
    ticket = (
        d["alpha"]
        .post(f"/api/v1/locked/instances/{instance_id}/ticket", json={})
        .json["data"]["ticket"]
    )
    args = {"token": ticket, "instance_id": instance_id, "exchange": True}
    with d["app"].app_context():
        set_config("challenge_visibility", "admins")
    assert (
        client.post(
            "/api/v1/locked/service/authorize", headers=headers, json=args
        ).status_code
        == 401
    )
    with d["app"].app_context():
        set_config("challenge_visibility", "public")
        LockedChallenge.query.get(d["challenges"][0]).requirements = {
            "prerequisites": [d["challenges"][1]]
        }
        db.session.commit()
    assert (
        client.post(
            "/api/v1/locked/service/authorize", headers=headers, json=args
        ).status_code
        == 401
    )


def test_failed_reset_cannot_bypass_team_quota(competition):
    d = competition
    ids = [running_instance(d, index) for index in (0, 1)]
    with d["app"].app_context():
        Instance.query.get(ids[0]).status = "failed"
        db.session.commit()
    running_instance(d, 2)
    assert (
        d["alpha"].post(f"/api/v1/locked/instances/{ids[0]}/reset", json={}).status_code
        == 409
    )


def test_capacity_deferral_and_outbox_recovery(competition):
    d = competition
    instance_id = running_instance(d)
    with d["app"].app_context():
        Instance.query.get(instance_id).status = "queued"
        db.session.commit()
        with patch("CTFd.plugins.locked.worker.runner_call", side_effect=Deferred()):
            assert process_one()
        job = Job.query.filter_by(kind="instance").one()
        assert job.status == "pending" and job.attempts == 0
        job.status, job.claimed_at = "processing", utcnow() - timedelta(minutes=6)
        db.session.commit()
        with patch(
            "CTFd.plugins.locked.worker.runner_call", return_value={"status": "running"}
        ):
            assert process_one()
        assert Job.query.get(job.id).status == "completed"
        assert Instance.query.get(instance_id).status == "running"


def test_retention_and_independent_health_alerts(competition):
    d = competition
    d["alpha"].post(f"/api/v1/locked/challenges/{d['challenges'][0]}/artifact", json={})
    with d["app"].app_context():
        row = Artifact.query.one()
        generate_artifact(row.id)
        inspect_health()
        inspect_health()
        assert Incident.query.filter_by(category="health_stale").count() == 2
        assert Job.query.filter_by(kind="webhook").count() == 2
        set_config("end", int((utcnow() - timedelta(days=31)).timestamp()))
        with patch(
            "CTFd.plugins.locked.worker.runner_call",
            return_value={"capacity": 20, "instances": []},
        ):
            maintenance()
        assert Artifact.query.one().status == "expired"
        assert Assignment.query.count() == 1
        assert Event.query.filter_by(kind="artifact.ready").count() == 0
        assert State.query.get("worker_heartbeat") is not None


def test_history_redaction_even_for_other_challenge_types(competition):
    d = competition
    flag = issued_flag(d, "alpha")
    from tests.helpers import gen_challenge, gen_flag

    with d["app"].app_context():
        challenge = gen_challenge(db, name="Legacy test", state="visible")
        gen_flag(db, challenge.id, content="legacy-answer")
        challenge_id = challenge.id
    assert (
        d["beta"]
        .post(
            "/api/v1/challenges/attempt",
            json={"challenge_id": challenge_id, "submission": flag},
        )
        .status_code
        == 200
    )
    with d["app"].app_context():
        assert (
            Submissions.query.filter_by(challenge_id=challenge_id).one().provided
            == "[redacted]"
        )


def test_membership_freeze_and_admin_override(competition):
    d = competition
    with d["app"].app_context():
        set_config("start", int((utcnow() - timedelta(minutes=5)).timestamp()))
    import pytest
    from flask import g
    from werkzeug.exceptions import Forbidden

    with d["app"].test_request_context("/"):
        g.locked_admin = False
        Users.query.get(d["alpha_user"]).team_id = d["gamma_team"]
        with pytest.raises(Forbidden):
            db.session.flush()
        db.session.rollback()
    reply = d["admin"].delete(
        f"/api/v1/teams/{d['alpha_team']}/members", json={"user_id": d["alpha_user"]}
    )
    assert reply.status_code == 200, reply.data
    assert (
        d["admin"]
        .post(
            f"/api/v1/teams/{d['gamma_team']}/members",
            json={"user_id": d["alpha_user"]},
        )
        .status_code
        == 200
    )
    with d["app"].app_context():
        assert Event.query.filter_by(kind="membership.override").count() == 2


def test_restrictions_and_release_preserve_gateway_access(competition):
    d = competition
    instance_id = running_instance(d)
    ticket = (
        d["alpha"]
        .post(f"/api/v1/locked/instances/{instance_id}/ticket", json={})
        .json["data"]["ticket"]
    )
    client = d["app"].test_client()
    headers = {"X-Locked-Service-Token": "service-test-" * 5}
    endpoint = "/api/v1/locked/service/authorize"
    grant = client.post(
        endpoint,
        headers=headers,
        json={"token": ticket, "instance_id": instance_id, "exchange": True},
    )
    assert grant.status_code == 200
    args = {"token": grant.json["data"]["token"], "instance_id": instance_id}
    for index in (1, 2, 3):
        from .conftest import attempt

        assert (
            attempt(d, "alpha", issued_flag(d, "beta", index), index).json["data"][
                "status"
            ]
            == "incorrect"
        )
    assert d["alpha"].get("/api/v1/locked/restriction").json["data"]["restricted"]
    assert client.post(endpoint, headers=headers, json=args).status_code == 200
    assert (
        d["admin"]
        .post(f"/api/v1/locked/admin/teams/{d['alpha_team']}/release", json={})
        .status_code
        == 200
    )
    assert client.post(endpoint, headers=headers, json=args).status_code == 200
