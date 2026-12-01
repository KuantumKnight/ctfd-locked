from datetime import datetime, timedelta, timezone

import pytest
from freezegun import freeze_time

from CTFd.models import ChallengeFiles, Challenges, Flags, Teams, Users, db
from CTFd.plugins.locked.models import Instance, LockedChallenge
from CTFd.utils.security.auth import generate_user_token
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user, register_user
from tests.kn1ghts.server.test_missions import challenge_ids, draft
from tests.kn1ghts.server.test_onboarding import API, mutate, publish, viewer
from tests.kn1ghts.server.test_waves import command


@pytest.fixture
def competition(monkeypatch):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    monkeypatch.setattr(
        "CTFd.plugins.kn1ghts.policy.START_AT",
        datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    app = create_ctfd(enable_plugins=True, user_mode="teams")
    try:
        for name in ("alpha", "beta", "reserve"):
            register_user(app, name=name, email=f"{name}@example.test")
        with app.app_context():
            for name in ("alpha", "beta"):
                team = Teams(name=name)
                db.session.add(team)
                db.session.flush()
                Users.query.filter_by(name=name).one().team_id = team.id
            challenge = Challenges(
                name="Synthetic parity challenge",
                description="Synthetic only",
                category="Training",
                value=100,
                type="standard",
                state="visible",
            )
            db.session.add(challenge)
            db.session.flush()
            db.session.add(
                Flags(
                    challenge_id=challenge.id, type="static", content="fixture-answer"
                )
            )
            db.session.add(
                ChallengeFiles(
                    challenge_id=challenge.id, location="private/fixture.txt"
                )
            )
            db.session.commit()
            challenge_id = challenge.id
            stages = [challenge_id, *challenge_ids()[:4]]
        publish_fixture_wave(app, stages)
        yield app, challenge_id
    finally:
        destroy_ctfd(app)


def publish_fixture_wave(app, ids, slug="parity"):
    admin = login_as_user(app, name="admin")
    wave = mutate(admin, "/staff/missions", draft(ids, slug)).json["data"]
    outcome = command(admin, wave, "publish", "publish")
    assert outcome.status_code == 200
    wave["version"] = outcome.json["data"]["version"]
    return admin, wave


def test_native_gates_use_the_same_ack_in_both_modes(competition, tmp_path):
    app, challenge_id = competition
    uploads = tmp_path / "uploads"
    (uploads / "private").mkdir(parents=True)
    (uploads / "private" / "fixture.txt").write_text(
        "Synthetic fixture", encoding="utf-8"
    )
    app.config.update(UPLOAD_PROVIDER="filesystem", UPLOAD_FOLDER=str(uploads))
    revision = publish(app, tmp_path, "Follow the competition rules.")
    alpha = login_as_user(app, name="alpha")
    beta = login_as_user(app, name="beta")
    reserve = login_as_user(app, name="reserve")
    routes = [
        "/api/v1/challenges",
        f"/api/v1/challenges/{challenge_id}",
        f"/api/v1/challenges/{challenge_id}/files",
        "/api/v1/hints",
        "/api/v1/unlocks",
        "/api/v1/solutions",
        f"/api/v1/locked/challenges/{challenge_id}/artifact",
    ]

    assert app.test_client().get(routes[0]).json["error"]["code"] == "auth_required"
    assert alpha.get("/challenges").location.endswith("/kn1ghts/#rules")
    assert alpha.get("/files/private/fixture.txt").status_code == 404
    for route in routes:
        assert alpha.get(route).json["error"]["code"] == "rules_required"
    result = alpha.post(
        "/api/v1/challenges/attempt",
        json={"challenge_id": challenge_id, "submission": "fixture-answer"},
    )
    assert result.status_code == 403
    assert result.json["error"]["code"] == "rules_required"

    with app.app_context():
        user = Users.query.filter_by(name="alpha").one()
        token = generate_user_token(
            user, expiration=datetime.utcnow() + timedelta(hours=1)
        ).value
    token_response = app.test_client().get(
        routes[0],
        content_type="application/json",
        headers={"Authorization": f"Token {token}"},
    )
    assert token_response.status_code == 403
    assert token_response.json["error"]["code"] == "rules_required"

    assert (
        mutate(reserve, "/rules/accept", {"revision_id": revision}).status_code == 200
    )
    assert reserve.get(routes[0]).json["error"]["code"] == "team_required"
    assert mutate(alpha, "/rules/accept", {"revision_id": revision}).status_code == 200
    for mode in ("native", "immersive"):
        assert (
            mutate(alpha, "/preferences", {"mode": mode}, method="PATCH").status_code
            == 200
        )
        assert viewer(alpha)["mode"] == mode
        response = alpha.get(routes[1])
        assert response.json["data"]["id"] == challenge_id
        assert response.cache_control.no_store
        assert beta.get(routes[1]).json["error"]["code"] == "rules_required"

    download = alpha.get("/files/private/fixture.txt")
    assert download.data == b"Synthetic fixture"
    assert download.cache_control.no_store
    admin = login_as_user(app, name="admin")
    attempt = {"challenge_id": challenge_id, "submission": "fixture-answer"}
    staff = admin.post("/api/v1/challenges/attempt", json=attempt)
    assert staff.status_code == 403
    assert staff.json["error"]["code"] == "staff_preview_required"
    assert (
        admin.post("/api/v1/challenges/attempt?preview=true", json=attempt).status_code
        == 200
    )

    accepted = alpha.post(
        "/api/v1/challenges/attempt",
        json={"challenge_id": challenge_id, "submission": "fixture-answer"},
    )
    assert accepted.status_code == 200
    assert accepted.json["data"]["status"] == "correct"

    publish(app, tmp_path, "Revised competition rules.")
    assert alpha.get(routes[1]).json["error"]["code"] == "rules_required"


def test_expired_session_redirects_native_and_denies_api(competition):
    app, _ = competition
    client = login_as_user(app, name="alpha")
    expired_at = (
        datetime.utcnow() + app.permanent_session_lifetime + timedelta(seconds=1)
    )
    with freeze_time(expired_at):
        response = client.get("/challenges")
        assert response.status_code == 302
        assert "/login?next=" in response.location
        assert client.get(API + "/rules").status_code == 401
        assert "viewer" not in client.get(API + "/bootstrap").json["data"]


def test_locked_gateway_rechecks_rules_after_publication(
    competition, tmp_path, monkeypatch
):
    app, _ = competition
    service_token = "local-service-token" * 4
    monkeypatch.setenv("LOCKED_SERVICE_TOKEN", service_token)
    alpha = login_as_user(app, name="alpha")
    revision = publish(app, tmp_path, "Follow the competition rules.")
    assert mutate(alpha, "/rules/accept", {"revision_id": revision}).status_code == 200
    with app.app_context():
        challenge = LockedChallenge(
            name="Synthetic service",
            description="Synthetic only",
            category="Training",
            value=100,
            type="locked",
            state="visible",
            manifest={"template": "web-example", "protocol": "web"},
            revision=1,
        )
        db.session.add(challenge)
        db.session.commit()
        challenge_id = challenge.id
        stages = [challenge_id, *challenge_ids()[:4]]
    admin, wave = publish_fixture_wave(app, stages, "gateway")

    provisioned = alpha.post(
        f"/api/v1/locked/challenges/{challenge_id}/instance", json={}
    )
    instance_id = provisioned.json["data"]["id"]
    with app.app_context():
        Instance.query.get(instance_id).status = "running"
        db.session.commit()

    issue = alpha.post(f"/api/v1/locked/instances/{instance_id}/ticket", json={})
    assert issue.status_code == 200
    ticket = issue.json["data"]["ticket"]
    endpoint = "/api/v1/locked/service/authorize"
    headers = {"X-Locked-Service-Token": service_token}
    runner = app.test_client()
    exchange = runner.post(
        endpoint,
        json={"token": ticket, "instance_id": instance_id, "exchange": True},
        headers=headers,
    )
    assert exchange.status_code == 200
    payload = {"token": exchange.json["data"]["token"], "instance_id": instance_id}
    assert runner.post(endpoint, json=payload, headers=headers).status_code == 200
    updated = publish(app, tmp_path, "Revised competition rules.")
    assert runner.post(endpoint, json=payload, headers=headers).status_code == 401
    assert mutate(alpha, "/rules/accept", {"revision_id": updated}).status_code == 200
    assert runner.post(endpoint, json=payload, headers=headers).status_code == 200
    assert command(admin, wave, "withdraw", "withdraw").status_code == 200
    assert runner.post(endpoint, json=payload, headers=headers).status_code == 401
    with app.app_context():
        from CTFd.plugins.locked.models import Grant, Job

        assert Instance.query.get(instance_id).status == "stopping"
        assert all(
            grant.revoked for grant in Grant.query.filter_by(instance_id=instance_id)
        )
        assert Job.query.filter_by(kind="stop", object_id=instance_id).count() == 1


def test_onboarding_presentation_uses_native_account_handlers(competition):
    app, _ = competition
    app.overridden_templates.update(
        {
            "kn1ghts/login.html": "Login {{ auth_next }} {% for error in errors %}{{ error }}{% endfor %}",
            "kn1ghts/register.html": "Register {{ auth_next }}",
            "kn1ghts/shell.html": "Onboarding {{ kn1ghts_onboarding }}",
        }
    )
    client = app.test_client()
    app.jinja_env.cache.clear()
    assert client.get("/login?next=//outside.example").data == b"Login /kn1ghts/ "
    assert client.get("/login?next=/settings").data == b"Login /settings "
    assert client.get("/register").data == b"Register /kn1ghts/"
    assert client.get("/kn1ghts/").data == b"Onboarding False"
    with client.session_transaction() as session:
        nonce = session["nonce"]
    response = client.post(
        "/login", data={"name": "alpha", "password": "wrong", "nonce": nonce}
    )
    assert b"Your username or password is incorrect" in response.data
    assert "viewer" not in client.get(API + "/bootstrap").json["data"]
    assert login_as_user(app, name="alpha").get("/kn1ghts/").data == b"Onboarding True"
    assert login_as_user(app, name="admin").get("/kn1ghts/").data == b"Onboarding False"
