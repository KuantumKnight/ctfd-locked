from datetime import datetime, timezone

import pytest

from CTFd.models import Teams, Users, db
from CTFd.plugins.locked import worker
from CTFd.plugins.locked.models import (
    Artifact,
    Assignment,
    Grant,
    LockedChallenge,
    utcnow,
)
from tests.helpers import login_as_user, register_user
from tests.kn1ghts.server.test_missions import draft
from tests.kn1ghts.server.test_onboarding import mutate, publish
from tests.kn1ghts.server.test_waves import command

LOCKED = "/api/v1/locked"


def post(client, path):
    return client.post(LOCKED + path, json={})


@pytest.fixture
def resources(event_app, tmp_path, monkeypatch):
    app, ids = event_app
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    monkeypatch.setenv("LOCKED_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    staff = login_as_user(app, name="admin")
    with app.app_context():
        locked = [
            LockedChallenge(
                name=f"Synthetic resource {index}",
                category="Training",
                value=10,
                state="visible",
                type="locked",
                revision=1,
                manifest={"generator": "forensic-v1", "template": "web-example"},
            )
            for index in range(2)
        ]
        db.session.add_all(locked + [Teams(name="Alpha"), Teams(name="Beta")])
        db.session.commit()
        stages = [row.id for row in locked] + ids[:3]
    rule = publish(app, tmp_path, "Synthetic rules")
    clients = {}
    for name, team in (("one", "Alpha"), ("mate", "Alpha"), ("other", "Beta")):
        register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            Users.query.filter_by(name=name).one().team_id = (
                Teams.query.filter_by(name=team).one().id
            )
            db.session.commit()
        clients[name] = login_as_user(app, name=name)
        assert (
            mutate(clients[name], "/rules/accept", {"revision_id": rule}).status_code
            == 200
        )
    response = mutate(staff, "/staff/missions", draft(stages))
    wave = response.json["data"]
    unpublished = post(clients["one"], f"/challenges/{stages[0]}/artifact")
    assert unpublished.status_code == 404, unpublished.get_data(as_text=True)
    published = command(staff, wave, "publish", "resource-publish")
    assert published.status_code == 200
    wave["version"] = published.json["data"]["version"]
    return app, stages, clients, staff, wave


def test_personalized_artifact_status_and_delivery(resources):
    app, stages, players, _, _ = resources
    one, mate, other = (players[name] for name in ("one", "mate", "other"))
    path = f"/challenges/{stages[0]}/artifact"
    assert one.get(LOCKED + path).json["data"]["status"] == "not_requested"
    with app.app_context():
        assert Assignment.query.count() == 0
    assert app.test_client().get(LOCKED + path).status_code == 401
    assert post(one, f"/challenges/{stages[1]}/artifact").status_code == 404
    for user in (one, mate, other):
        assert post(user, path).json["data"] == {
            "status": "queued",
            "error": None,
            "download": None,
        }
    with app.app_context():
        assert Artifact.query.count() == 2
        assert worker.process_one(("artifact",))
        assert worker.process_one(("artifact",))
    first = one.get(LOCKED + path).json["data"]["download"]
    second = other.get(LOCKED + path).json["data"]["download"]
    assert first != second
    delivery = one.get(first)
    assert delivery.headers["Cache-Control"] == "no-store"
    assert delivery.data == mate.get(first).data
    assert delivery.data != other.get(second).data
    denied = other.get(first)
    assert denied.status_code == 404 and denied.headers["Cache-Control"] == "no-store"
    assert app.test_client().get(first).status_code == 401


def test_withdrawal_during_artifact_generation(resources, monkeypatch, tmp_path):
    app, stages, players, staff, wave = resources
    path = f"/challenges/{stages[0]}/artifact"
    assert post(players["one"], path).status_code == 200
    original = worker.GENERATORS["forensic-v1"]

    def withdraw(assignment):
        assert command(staff, wave, "withdraw", "resource-withdraw").status_code == 200
        return original(assignment)

    monkeypatch.setitem(worker.GENERATORS, "forensic-v1", withdraw)
    with app.app_context():
        worker.generate_artifact(Artifact.query.one().id)
        row = Artifact.query.one()
        assert row.status == "failed" and row.location is None
        download = f"{LOCKED}/artifacts/{row.id}/download"
    assert players["one"].get(download).status_code == 404
    assert list((tmp_path / "artifacts").iterdir()) == []


def test_runner_commands_recheck_and_release_transaction(resources, monkeypatch):
    from CTFd.plugins.locked.models import Instance

    app, stages, players, staff, wave = resources
    one = players["one"]
    path = f"/challenges/{stages[0]}/instance"
    assert post(one, f"/challenges/{stages[1]}/instance").status_code == 404
    row = post(one, path).json["data"]
    instance_id = row["id"]
    assert post(one, path).json["data"] == row
    calls = []

    def runner(method, path, body):
        assert not db.session().in_transaction()
        calls.append((method, body["generation"]))
        if method == "PUT":
            assert (
                command(staff, wave, "withdraw", "during-provision").status_code == 200
            )
        return {"status": "running" if method == "PUT" else "stopped"}

    monkeypatch.setattr(worker, "runner_call", runner)
    with app.app_context():
        assert worker.process_one(("instance",))
        assert Instance.query.one().status == "stopping"
        assert worker.process_one(("stop",))
        assert Instance.query.one().status == "stopped"
    assert calls == [("PUT", 1), ("DELETE", 2)]
    assert post(one, f"/instances/{instance_id}/ticket").status_code == 404


def test_gateway_grant_replay_and_stop_retries(resources, monkeypatch):
    from CTFd.plugins.locked.models import Instance

    app, stages, players, _, _ = resources
    one, other = players["one"], players["other"]
    token = "synthetic-service-" * 3
    monkeypatch.setenv("LOCKED_SERVICE_TOKEN", token)
    path = f"/challenges/{stages[0]}/instance"
    instance_id = post(one, path).json["data"]["id"]
    instance = f"/instances/{instance_id}"
    assert post(other, instance + "/ticket").status_code == 404
    with app.app_context():
        Instance.query.one().status = "running"
        db.session.commit()
    ticket = post(one, instance + "/ticket").json["data"]["ticket"]
    callback = app.test_client()

    def authorize(grant, exchange=False):
        return callback.post(
            LOCKED + "/service/authorize",
            json={"instance_id": instance_id, "token": grant, "exchange": exchange},
            headers={"X-Locked-Service-Token": token},
        )

    gateway_session = authorize(ticket, exchange=True).json["data"]["token"]
    assert authorize(ticket, exchange=True).status_code == 401
    assert authorize(gateway_session).status_code == 200
    with app.app_context():
        Grant.query.filter_by(kind="session").one().expires_at = utcnow()
        db.session.commit()
    assert authorize(gateway_session).status_code == 401
    renewed = post(one, instance + "/ticket").json["data"]["ticket"]
    gateway_session = authorize(renewed, exchange=True).json["data"]["token"]
    stopping = post(one, instance + "/stop").json["data"]
    assert stopping["status"] == "stopping"
    assert post(one, instance + "/stop").json["data"] == stopping
    assert authorize(gateway_session).status_code == 401
    assert post(one, instance + "/ticket").status_code == 409


@pytest.mark.parametrize("kind", ["artifact", "instance"])
def test_concurrent_team_resources_deduplicate_on_mariadb(resources, kind):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from CTFd.plugins.locked.models import Instance, Job

    app, stages, players, _, _ = resources
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("MariaDB is required to verify concurrent resource claims")
    barrier = Barrier(3)

    def request_resource(client):
        barrier.wait(timeout=5)
        return post(client, f"/challenges/{stages[0]}/{kind}")

    with ThreadPoolExecutor(3) as pool:
        responses = list(pool.map(request_resource, players.values()))
    assert [result.status_code for result in responses] == [200] * 3
    with app.app_context():
        assert Assignment.query.count() == 2
        assert (Artifact if kind == "artifact" else Instance).query.count() == 2
        assert Job.query.filter_by(kind=kind).count() == 2


def test_native_file_storage_denies_unsigned_reuse_and_s3(resources, tmp_path):
    from CTFd.models import ChallengeFiles, SolutionFiles, Solutions, SolutionUnlocks

    app, stages, players, staff, wave = resources
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    app.config.update(UPLOAD_PROVIDER="filesystem", UPLOAD_FOLDER=str(uploads))
    for name in ("training.txt", "solution.txt"):
        (uploads / name).write_bytes(b"Synthetic fixture")
    with app.app_context():
        solution = Solutions(challenge_id=stages[0], state="visible", content="Fixture")
        db.session.add(solution)
        db.session.flush()
        db.session.add_all(
            [
                ChallengeFiles(challenge_id=stages[0], location="training.txt"),
                SolutionFiles(solution_id=solution.id, location="solution.txt"),
            ]
        )
        db.session.commit()
        solution_id = solution.id
    one, other = players["one"], players["other"]
    path = "/files/training.txt"
    training = one.get(path)
    assert training.data == b"Synthetic fixture" and training.cache_control.no_store
    anonymous = app.test_client().get(
        path, headers={"If-None-Match": training.headers["ETag"]}
    )
    assert anonymous.status_code == 404 and anonymous.cache_control.no_store
    solution_url = "/files/solution.txt"
    assert one.get(solution_url).status_code == 404
    with app.app_context():
        owner = Users.query.filter_by(name="one").one()
        db.session.add(
            SolutionUnlocks(team_id=owner.team_id, user_id=owner.id, target=solution_id)
        )
        db.session.commit()
    assert one.get(solution_url).data == b"Synthetic fixture"
    assert other.get(solution_url).status_code == 404
    app.config["UPLOAD_PROVIDER"] = "s3"
    blocked = one.get(path)
    assert blocked.status_code == 404 and "Location" not in blocked.headers
    app.config["UPLOAD_PROVIDER"] = "filesystem"
    assert command(staff, wave, "withdraw", "withdraw-native").status_code == 200
    stale = one.get(path, headers={"If-None-Match": training.headers["ETag"]})
    assert stale.status_code == 404 and stale.cache_control.no_store


def test_resource_session_and_csrf_are_required(resources):
    app, stages, players, _, _ = resources
    one = players["one"]
    endpoint = f"{LOCKED}/challenges/{stages[0]}/artifact"
    assert one.post(endpoint, data={"action": "request"}).status_code == 403
    assert (
        one.post(
            endpoint, data={"action": "request"}, headers={"Authorization": "unused"}
        ).status_code
        == 401
    )
    assert one.get(endpoint).status_code == 200
    one.get("/logout")
    assert one.get(endpoint).status_code == 401
    with app.app_context():
        assert Artifact.query.count() == 0


def test_superseded_revision_denies_old_bytes_and_skips_old_provision(
    resources, monkeypatch
):
    from CTFd.plugins.locked.models import Instance, Job

    app, stages, players, staff, _ = resources
    one = players["one"]
    challenge = f"/challenges/{stages[0]}"
    assert post(one, challenge + "/artifact").status_code == 200
    instance_id = post(one, challenge + "/instance").json["data"]["id"]
    with app.app_context():
        assert worker.process_one(("artifact",))
    url = one.get(LOCKED + challenge + "/artifact").json["data"]["download"]

    revision = staff.post(
        LOCKED + "/admin" + challenge + "/revision",
        json={
            "confirm": True,
            "manifest": {"generator": "forensic-v1", "template": "web-example"},
        },
    )
    assert revision.status_code == 200
    assert one.get(url).status_code == 409
    assert (
        one.get(LOCKED + challenge + "/artifact").json["data"]["status"]
        == "not_requested"
    )
    assert post(one, f"/instances/{instance_id}/ticket").status_code == 409
    calls = []

    def runner(method, path, data):
        calls.append((method, data["generation"]))
        return {"status": "stopped"}

    monkeypatch.setattr(worker, "runner_call", runner)
    with app.app_context():
        assert worker.process_one(("instance",))
        old_job = Job.query.filter_by(kind="instance").one()
        old_job.status = "failed"
        db.session.commit()
        stale_retry = staff.post(f"{LOCKED}/admin/jobs/{old_job.id}/retry", json={})
        assert stale_retry.status_code == 409
        assert worker.process_one(("stop",))
        assert Instance.query.one().status == "stopped"
    assert calls == [("DELETE", 2)]
