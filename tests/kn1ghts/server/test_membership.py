from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from CTFd.cache import cache
from CTFd.models import Teams, Users
from CTFd.utils import set_config
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user, register_user


@pytest.fixture
def team_app(monkeypatch):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    app = create_ctfd(enable_plugins=True, user_mode="teams")
    try:
        for name in ("captain", "member", "recruit", "reserve"):
            register_user(app, name=name, email=f"{name}@example.test")
        captain = login_as_user(app, name="captain")
        assert submit(captain, "/teams/new").status_code == 302
        assert (
            submit(login_as_user(app, name="member"), "/teams/join").status_code == 302
        )
        yield app
    finally:
        destroy_ctfd(app)


def submit(client, path):
    with client.session_transaction() as session:
        nonce = session["nonce"]
    return client.post(
        path, data={"name": "agency", "password": "password", "nonce": nonce}
    )


def invite_path(app):
    with app.app_context():
        code = Teams.query.filter_by(name="agency").one().get_invite_code()
        return f"/teams/invite?code={code}"


def test_invite_join_and_staff_cannot_overfill(team_app):
    assert (
        submit(
            login_as_user(team_app, name="recruit"), invite_path(team_app)
        ).status_code
        == 302
    )
    assert (
        submit(login_as_user(team_app, name="reserve"), "/teams/join").status_code
        == 403
    )
    with team_app.app_context():
        team_id = Teams.query.filter_by(name="agency").one().id
        reserve_id = Users.query.filter_by(name="reserve").one().id
    admin = login_as_user(team_app, name="admin")
    denied = admin.post(
        f"/api/v1/teams/{team_id}/members",
        json={"user_id": reserve_id},
    )
    assert denied.status_code == 403
    assert b"three active members" in denied.data


def test_locked_freeze_still_blocks_join(team_app):
    with team_app.app_context():
        set_config("start", 1)
    assert (
        submit(login_as_user(team_app, name="recruit"), "/teams/join").status_code
        == 403
    )


def test_concurrent_invite_and_password_join(team_app):
    if team_app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
        pytest.skip("Requires MariaDB row locking")

    clients = [login_as_user(team_app, name=name) for name in ("recruit", "reserve")]
    barrier = Barrier(2)

    def join(client, route):
        barrier.wait(timeout=10)
        return submit(client, route).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(join, clients, [invite_path(team_app), "/teams/join"]))
    assert sorted(results) == [302, 403]
    with team_app.app_context():
        assert len(Teams.query.filter_by(name="agency").one().members) == 3


def test_native_login_rotates_nonce_and_rejects_external_return(team_app):
    client = team_app.test_client()
    assert client.get("/login").status_code == 200
    with client.session_transaction() as session:
        old_nonce = session["nonce"]
        old_sid = session.sid
    response = client.post(
        "/login?next=//external.example/",
        data={"name": "recruit", "password": "password", "nonce": old_nonce},
    )
    assert response.status_code == 302
    assert response.location.endswith("/challenges")
    with client.session_transaction() as session:
        assert session["nonce"] != old_nonce
        assert session.sid != old_sid
    with team_app.app_context():
        assert cache.get(team_app.session_interface.key_prefix + old_sid) is None
