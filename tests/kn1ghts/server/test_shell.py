from unittest.mock import patch

import pytest
from jinja2 import DictLoader, TemplateNotFound

from CTFd import create_app
from CTFd.config import TestingConfig
from tests.helpers import create_ctfd, destroy_ctfd, login_as_user


@pytest.mark.parametrize("template_installed", [False, True])
def test_shell_mount_on_fresh_setup(monkeypatch, template_installed):
    class PreviewConfig(TestingConfig):
        KN1GHTS_LOCAL_PREVIEW = True

    monkeypatch.setenv("KN1GHTS_ENABLED", "true")
    app = create_ctfd(enable_plugins=True, config=PreviewConfig)
    try:
        client = app.test_client()
        if template_installed:
            monkeypatch.setattr(
                app.blueprints["kn1ghts"],
                "jinja_loader",
                DictLoader({"kn1ghts/shell.html": "Installed shell"}),
            )
            assert client.get("/kn1ghts/").data == b"Installed shell"
        with patch(
            "CTFd.plugins.kn1ghts.projections.render_template",
            side_effect=TemplateNotFound("kn1ghts/shell.html"),
        ) as render:
            assert client.get("/kn1ghts/").status_code == 404
            render.assert_called_once_with(
                "kn1ghts/shell.html", kn1ghts_onboarding=False
            )
        app.jinja_env.cache.clear()
        app.overridden_templates[
            "kn1ghts/shell.html"
        ] = '<a href="{{ url_for("auth.login") }}">Sign in</a>'
        response = client.get("/kn1ghts/")
        assert response.status_code == 200
        assert response.cache_control.no_store
        assert b'href="/login"' in response.data
        assert client.get("/kn1ghts/room").status_code == 404

        client = login_as_user(app, name="admin")
        data = client.get("/api/v1/kn1ghts/bootstrap").json["data"]
        assert data["event"]["name"] == "KN1GHTS Synthetic Preview"
        assert data["viewer"]["authenticated"] is True
    finally:
        destroy_ctfd(app)


@pytest.mark.parametrize("enabled", ["true", "false"])
def test_normal_startup_rejects_fixture_env(monkeypatch, enabled):
    class ProductionSettings(TestingConfig):
        TESTING = False
        SAFE_MODE = False
        SQLALCHEMY_DATABASE_URI = "sqlite://"

    monkeypatch.setenv("KN1GHTS_ENABLED", enabled)
    monkeypatch.setenv("KN1GHTS_FIXTURE_MODE", "true")
    with pytest.raises(ValueError, match="loopback preview launcher"):
        create_app(ProductionSettings)
