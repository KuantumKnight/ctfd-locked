import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

import pytest
from freezegun import freeze_time

from CTFd.models import Fails, Solves, Users, db
from CTFd.plugins.locked.models import (
    Artifact,
    Assignment,
    Event,
    Incident,
    Instance,
    Job,
    LockedChallenge,
    Restriction,
    utcnow,
)
from CTFd.plugins.locked.worker import generate_artifact, process_one
from CTFd.utils import set_config

from .conftest import attempt, issued_flag


def test_own_flags_teammates_and_redaction(competition):
    d = competition
    flag = issued_flag(d, "alpha")
    result = attempt(d, "alpha", flag)
    assert result.status_code == 200, result.data
    assert result.json["data"]["status"] == "correct"
    assert attempt(d, "mate", flag).json["data"]["status"] == "already_solved"
    assert attempt(d, "beta", flag).json["data"]["status"] == "incorrect"
    assert (
        attempt(d, "alpha", issued_flag(d, "beta")).json["data"]["status"]
        == "incorrect"
    )
    with d["app"].app_context():
        assert Solves.query.count() == 1
        assert Solves.query.first().provided == "[redacted]"
        assert Fails.query.first().provided == "[redacted]"
        assert flag not in json.dumps([e.details for e in Event.query.all()])
        incident = Incident.query.filter_by(
            category="foreign_flag", team_id=d["beta_team"]
        ).one()
        assert incident.owner_team_id == d["alpha_team"]
        assert incident.team_id == d["beta_team"]
        assert incident.confidence == "direct_observation"
    assert flag not in d["beta"].get("/api/v1/locked/admin/incidents").get_data(
        as_text=True
    )


def test_distinct_threshold_blocks_without_consuming_attempts(competition):
    d = competition
    flags = [issued_flag(d, "alpha", n) for n in range(3)]
    for _ in range(3):
        assert attempt(d, "beta", flags[0]).status_code == 200
    assert (
        d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"] is False
    )
    attempt(d, "beta", flags[1], 1)
    attempt(d, "beta", flags[2], 2)
    own = issued_flag(d, "beta", 3)
    with d["app"].app_context():
        before = Fails.query.count()
        until = Restriction.query.get(d["beta_team"]).until
    blocked = attempt(d, "beta", own, 3)
    assert blocked.status_code == 423
    assert blocked.json["data"]["status"] == "restricted"
    with d["app"].app_context():
        assert Fails.query.count() == before
        assert Restriction.query.get(d["beta_team"]).until == until
        assert Solves.query.count() == 0
    assert (
        d["beta"]
        .post(f"/api/v1/locked/challenges/{d['challenges'][0]}/artifact", json={})
        .status_code
        == 200
    )


def test_expiry_and_release_do_not_reapply_old_matches(competition):
    d = competition
    with freeze_time("2026-10-06 18:00:00"):
        flags = [issued_flag(d, "alpha", n) for n in range(3)]
        for n, flag in enumerate(flags):
            attempt(d, "beta", flag, n)
    with freeze_time("2026-10-06 18:10:01"):
        assert (
            not d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
        )
        attempt(d, "beta", flags[0])
        assert (
            not d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
        )
        for n in (1, 2):
            attempt(d, "beta", flags[n], n)
        assert d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
        reply = d["admin"].post(
            f"/api/v1/locked/admin/teams/{d['beta_team']}/release", json={}
        )
        assert reply.status_code == 200
        attempt(d, "beta", flags[0])
        assert (
            not d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
        )


def test_old_window_matches_do_not_count(competition):
    d = competition
    flags = [issued_flag(d, "alpha", n) for n in range(3)]
    with freeze_time("2026-10-06 18:00:00"):
        attempt(d, "beta", flags[0])
        attempt(d, "beta", flags[1], 1)
    with freeze_time("2026-10-06 18:10:01"):
        attempt(d, "beta", flags[2], 2)
        assert (
            not d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
        )


def test_artifact_generation_stability_and_team_authorization(competition):
    d = competition
    path = f"/api/v1/locked/challenges/{d['challenges'][0]}/artifact"
    assert d["alpha"].post(path, json={}).json["data"]["status"] == "queued"
    with d["app"].app_context():
        row = Artifact.query.first()
        generate_artifact(row.id)
        first_location = row.location
        generate_artifact(row.id)
        assert row.location == first_location
    result = d["alpha"].get(path).json["data"]
    content = d["alpha"].get(result["download"])
    assert content.status_code == 200
    assert content.data.startswith(b"PK")
    assert d["mate"].get(result["download"]).data == content.data
    for _ in range(3):
        assert d["beta"].get(result["download"]).status_code == 404
    with d["app"].app_context():
        assert Incident.query.filter_by(category="cross_team_access").count() >= 1


def test_visibility_prerequisites_and_timing_protect_resources(competition):
    d = competition
    with d["app"].app_context():
        c = LockedChallenge.query.get(d["challenges"][1])
        c.requirements = {"prerequisites": [d["challenges"][0]]}
        db.session.commit()
    path = f"/api/v1/locked/challenges/{d['challenges'][1]}/artifact"
    assert d["alpha"].post(path, json={}).status_code == 404
    attempt(d, "alpha", issued_flag(d, "alpha"))
    assert d["alpha"].post(path, json={}).status_code == 200
    with d["app"].app_context():
        set_config("paused", True)
    assert d["alpha"].get(path).status_code == 403


def test_incident_behavior_alone_never_restricts(competition):
    d = competition
    for n in range(3):
        attempt(d, "alpha", issued_flag(d, "alpha", n), n)
        attempt(d, "beta", issued_flag(d, "beta", n), n)
    with d["app"].app_context():
        assert Incident.query.filter_by(category="correlated_solves").count() >= 1
        assert (
            Incident.query.filter_by(category="correlated_solves").first().confidence
            == "low"
        )
        assert not Restriction.query.get(d["beta_team"]).until
        assert Solves.query.count() == 6


def test_admin_preview_issues_no_flags_or_incidents(competition):
    d = competition
    reply = d["admin"].post(
        "/api/v1/challenges/attempt?preview=true",
        json={"challenge_id": d["challenges"][0], "submission": "CTF{anything}"},
    )
    assert reply.status_code == 200
    with d["app"].app_context():
        assert Assignment.query.count() == 0
        assert Incident.query.count() == 0


def test_instance_quotas_and_idempotent_starts(competition):
    d = competition
    with d["app"].app_context():
        for cid in d["challenges"]:
            LockedChallenge.query.get(cid).manifest = {
                "template": "web-example",
                "protocol": "web",
            }
        db.session.commit()
    for index in (0, 0, 1):
        reply = d["alpha"].post(
            f"/api/v1/locked/challenges/{d['challenges'][index]}/instance", json={}
        )
        assert reply.status_code == 200
    assert (
        d["alpha"]
        .post(f"/api/v1/locked/challenges/{d['challenges'][2]}/instance", json={})
        .status_code
        == 409
    )
    with d["app"].app_context():
        assert Instance.query.count() == 2
        assert Job.query.filter_by(kind="instance").count() == 2


def test_gateway_single_use_and_live_membership(competition):
    d = competition
    with d["app"].app_context():
        c = LockedChallenge.query.get(d["challenges"][0])
        c.manifest = {"template": "web-example", "protocol": "web"}
        db.session.commit()
    row = (
        d["alpha"]
        .post(f"/api/v1/locked/challenges/{d['challenges'][0]}/instance", json={})
        .json["data"]
    )
    with d["app"].app_context():
        instance = Instance.query.get(row["id"])
        instance.status = "running"
        db.session.commit()
    ticket = (
        d["alpha"]
        .post(f"/api/v1/locked/instances/{row['id']}/ticket", json={})
        .json["data"]["ticket"]
    )
    client = d["app"].test_client()
    headers = {"X-Locked-Service-Token": "service-test-" * 5}
    endpoint = "/api/v1/locked/service/authorize"
    assert (
        client.post(
            endpoint, json={"token": ticket, "instance_id": row["id"], "exchange": True}
        ).status_code
        == 401
    )
    reply = client.post(
        endpoint,
        json={"token": ticket, "instance_id": row["id"], "exchange": True},
        headers=headers,
    )
    assert reply.status_code == 200, reply.data
    token = reply.json["data"]["token"]
    assert (
        client.post(
            endpoint,
            json={"token": ticket, "instance_id": row["id"], "exchange": True},
            headers=headers,
        ).status_code
        == 401
    )
    assert (
        client.post(
            endpoint, json={"token": token, "instance_id": row["id"]}, headers=headers
        ).status_code
        == 200
    )
    with d["app"].app_context():
        Users.query.get(d["alpha_user"]).team_id = d["gamma_team"]
        db.session.commit()
    assert (
        client.post(
            endpoint, json={"token": token, "instance_id": row["id"]}, headers=headers
        ).status_code
        == 401
    )


def test_content_freeze_and_explicit_revision(competition):
    d = competition
    issued_flag(d, "alpha")
    reply = d["admin"].patch(
        f"/api/v1/challenges/{d['challenges'][0]}",
        json={"manifest": {"template": "web-example", "protocol": "web"}},
    )
    assert reply.status_code >= 400
    path = f"/api/v1/locked/admin/challenges/{d['challenges'][0]}/revision"
    assert (
        d["admin"]
        .post(path, json={"manifest": {"generator": "forensic-v1"}})
        .status_code
        == 400
    )
    assert (
        d["admin"]
        .post(path, json={"confirm": True, "manifest": {"generator": "forensic-v1"}})
        .json["data"]["revision"]
        == 2
    )


def test_csrf_and_admin_boundaries(competition):
    d = competition
    assert d["alpha"].get("/api/v1/locked/admin/health").status_code == 403
    # Use Flask's plain test client so the upstream helper doesn't add the CSRF header.
    client = d["app"].test_client()
    with d[
        "alpha"
    ].session_transaction() as source, client.session_transaction() as target:
        target.update(source)
    from flask.testing import FlaskClient

    reply = FlaskClient.open(
        client,
        f"/api/v1/locked/challenges/{d['challenges'][0]}/artifact",
        method="POST",
        json={},
    )
    assert reply.status_code == 403


def test_job_failure_retry_and_safe_errors(competition):
    d = competition
    d["alpha"].post(f"/api/v1/locked/challenges/{d['challenges'][0]}/artifact", json={})
    with d["app"].app_context():
        with patch(
            "CTFd.plugins.locked.worker.GENERATORS",
            {"forensic-v1": lambda _: (_ for _ in ()).throw(RuntimeError("SECRET"))},
        ):
            for _ in range(5):
                row = Job.query.filter_by(kind="artifact").one()
                row.available_at = utcnow() - timedelta(seconds=1)
                db.session.commit()
                assert process_one()
        row = Job.query.filter_by(kind="artifact").one()
        assert row.status == "failed" and "SECRET" not in row.error
        assert Artifact.query.first().status == "failed"
        assert Incident.query.filter_by(category="operational_failure").count() == 1


def test_concurrent_foreign_flags_on_mariadb(competition):
    d = competition
    with d["app"].app_context():
        if db.engine.dialect.name == "sqlite":
            pytest.skip("MariaDB CI verifies actual database row-lock concurrency")
    flags = [issued_flag(d, "alpha", n) for n in range(3)]
    from tests.helpers import login_as_user

    clients = [login_as_user(d["app"], "beta") for _ in flags]

    def submit(index):
        return (
            clients[index]
            .post(
                "/api/v1/challenges/attempt",
                json={
                    "challenge_id": d["challenges"][index],
                    "submission": flags[index],
                },
            )
            .status_code
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(submit, range(3))) == [200, 200, 200]
    assert d["beta"].get("/api/v1/locked/restriction").json["data"]["restricted"]
