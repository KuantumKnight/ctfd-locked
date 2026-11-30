import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from tests.helpers import create_ctfd, destroy_ctfd, login_as_user, register_user

API = "/api/v1/kn1ghts"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    app = create_ctfd(enable_plugins=True, user_mode="teams")
    try:
        register_user(app)
        yield app
    finally:
        destroy_ctfd(app)


def publish(app, tmp_path, body):
    rules = tmp_path / "rules.txt"
    rules.write_text(body, encoding="utf-8")
    result = app.test_cli_runner().invoke(args=["kn1ghts-publish-rules", str(rules)])
    assert result.exit_code == 0, result.output
    return int(result.output.split()[-1])


def mutate(client, path, data, method="POST"):
    with client.session_transaction() as session:
        nonce = session["nonce"]
    return client.open(
        API + path,
        method=method,
        data=json.dumps(data),
        content_type="application/json",
        headers={"CSRF-Token": nonce},
    )


def viewer(client):
    return client.get(API + "/bootstrap").json["data"]["viewer"]


def test_onboarding_persists_and_rules_revisions_require_explicit_ack(app, tmp_path):
    client = login_as_user(app)
    assert client.get(API + "/rules").status_code == 503
    first = publish(app, tmp_path, "Follow the competition rules.")
    assert client.get(API + "/rules").json == {
        "success": True,
        "data": {"revision_id": first, "body": "Follow the competition rules."},
    }
    assert (
        mutate(client, "/intro", {"action": "advance", "checkpoint": 2}).status_code
        == 409
    )
    for _ in range(2):
        result = mutate(client, "/intro", {"action": "advance", "checkpoint": 1})
        assert result.json["data"] == {"intro_state": "in_progress", "checkpoint": 1}
    result = mutate(client, "/intro", {"action": "skip"})
    assert result.json["data"] == {"intro_state": "skipped", "checkpoint": 1}
    assert viewer(client)["rules_required"] is True
    assert mutate(client, "/preferences", {"mode": "native"}, method="PATCH").json[
        "data"
    ] == {"mode": "native"}
    assert (
        client.post(
            API + "/rules/accept",
            data=json.dumps({"revision_id": first}),
            content_type="application/json",
        ).status_code
        == 403
    )
    assert mutate(client, "/rules/accept", {"revision_id": True}).status_code == 422
    for _ in range(2):
        assert mutate(client, "/rules/accept", {"revision_id": first}).json["data"] == {
            "accepted": True
        }

    client = login_as_user(app)
    assert viewer(client) == {
        "authenticated": True,
        "intro_state": "skipped",
        "checkpoint": 1,
        "mode": "native",
        "rules_required": False,
        "team_present": False,
    }

    second = publish(app, tmp_path, "New competition rules.")
    assert second != first
    assert viewer(client)["rules_required"] is True
    stale = mutate(client, "/rules/accept", {"revision_id": first})
    assert stale.status_code == 409
    assert stale.json["error"]["code"] == "stale_revision"
    assert mutate(client, "/rules/accept", {"revision_id": second}).status_code == 200
    assert viewer(client)["rules_required"] is False


def test_accepting_rules_does_not_complete_intro(app, tmp_path):
    revision = publish(app, tmp_path, "Follow the competition rules.")
    client = login_as_user(app)
    assert mutate(client, "/rules/accept", {"revision_id": revision}).status_code == 200
    assert viewer(client)["intro_state"] == "not_started"
    for checkpoint in range(1, 7):
        assert (
            mutate(
                client, "/intro", {"action": "advance", "checkpoint": checkpoint}
            ).status_code
            == 200
        )
    assert mutate(client, "/intro", {"action": "complete"}).json["data"] == {
        "intro_state": "completed",
        "checkpoint": 6,
    }
    assert (
        mutate(client, "/intro", {"action": "skip"}).json["data"]["intro_state"]
        == "completed"
    )


def test_concurrent_ack_and_intro_advance_are_idempotent(app, tmp_path):
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("Requires MariaDB row locking")

    revision = publish(app, tmp_path, "Follow the competition rules.")
    clients = [login_as_user(app), login_as_user(app)]
    barrier = Barrier(2)

    def advance_and_accept(client):
        barrier.wait(timeout=10)
        progress = mutate(client, "/intro", {"action": "advance", "checkpoint": 1})
        barrier.wait(timeout=10)
        accepted = mutate(client, "/rules/accept", {"revision_id": revision})
        return progress.json["data"], accepted.json["data"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(advance_and_accept, clients))
    assert results == [
        ({"intro_state": "in_progress", "checkpoint": 1}, {"accepted": True}),
        ({"intro_state": "in_progress", "checkpoint": 1}, {"accepted": True}),
    ]
