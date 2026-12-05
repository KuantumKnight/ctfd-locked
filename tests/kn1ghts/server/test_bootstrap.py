from datetime import datetime
from unittest.mock import patch

import pytest

from CTFd.plugins.kn1ghts.projections import shell
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user

URL = "/api/v1/kn1ghts/bootstrap"


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    monkeypatch.setenv("KN1GHTS_END_AT", "2026-12-27T10:00:00+05:30")
    app = create_ctfd(enable_plugins=True)
    yield app
    destroy_ctfd(app)


@pytest.mark.parametrize(
    ("now", "state"),
    [
        ("2026-12-27T03:29:59Z", "upcoming"),
        ("2026-12-27T03:30:00Z", "open"),
        ("2026-12-27T04:30:00Z", "ended"),
    ],
)
def test_public_bootstrap(app, now, state):
    with patch(
        "CTFd.plugins.kn1ghts.config.now_utc", return_value=datetime.fromisoformat(now)
    ):
        response = app.test_client().get(URL, query_string={"state": "open"})
    assert response.status_code == 200
    assert response.cache_control.no_store
    assert response.json == {
        "success": True,
        "data": {
            "event": {
                "name": "KN1GHTS",
                "start_at": "2026-12-27T03:30:00Z",
                "end_at": "2026-12-27T04:30:00Z",
                "server_now": now,
                "state": state,
                "close_status": "pending" if state == "ended" else "not_due",
            }
        },
    }


def test_bootstrap_uses_native_session(app):
    client = login_as_user(app, name="admin")
    response = client.get(URL)
    assert response.cache_control.no_store
    assert set(response.json) == {"success", "data"}
    assert set(response.json["data"]) == {"event", "viewer"}
    assert set(response.json["data"]["event"]) == {
        "name",
        "start_at",
        "end_at",
        "server_now",
        "state",
        "close_status",
    }
    assert response.json["data"]["viewer"] == {
        "authenticated": True,
        "mode": "immersive",
        "intro_state": "not_started",
        "checkpoint": 0,
        "rules_required": True,
        "team_present": False,
    }
    with client.session_transaction() as session:
        session.clear()
    assert "viewer" not in client.get(URL).json["data"]


def test_disabled_preserves_native_routes(monkeypatch):
    monkeypatch.delenv("KN1GHTS_ENABLED", raising=False)
    app = create_ctfd(enable_plugins=True)
    try:
        client = app.test_client()
        assert client.get(URL).status_code == 404
        assert client.get("/kn1ghts/").status_code == 404
        assert client.get("/login").status_code == 200
        assert client.get("/api/v1/locked/records").status_code == 200
    finally:
        destroy_ctfd(app)


@pytest.mark.parametrize(
    ("root", "bundled"), [("/", False), ("/", True), ("/event", True)]
)
def test_native_phone_script_is_registered_when_bundled(
    monkeypatch, tmp_path, root, bundled
):
    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    monkeypatch.setattr(shell, "static_folder", str(tmp_path))
    if bundled:
        script = tmp_path / "js" / "native-phone.js"
        script.parent.mkdir()
        script.write_text("// Synthetic registration fixture.", encoding="utf-8")
    app = create_ctfd(enable_plugins=True, application_root=root)
    try:
        with app.app_context():
            asset_url = root.rstrip("/") + "/kn1ghts/static/js/native-phone.js"
            scripts = app.jinja_env.globals["Plugins"].scripts
            assert (f'src="{asset_url}"' in scripts) is bundled
    finally:
        destroy_ctfd(app)
