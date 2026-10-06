import json
import os

from cryptography.fernet import Fernet

from CTFd.plugins import (
    register_admin_plugin_menu_bar,
    register_admin_plugin_script,
    register_user_page_menu_bar,
)
from CTFd.plugins.challenges import CHALLENGE_CLASSES
from CTFd.plugins.migrations import upgrade
from locked_core.security import Vault


def load(app):
    from . import hooks
    from .challenge import TeamLockedChallenge
    from .routes import bp

    encryption = os.environ.get("LOCKED_ENCRYPTION_KEY")
    digest = os.environ.get("LOCKED_DIGEST_KEY")
    if app.config.get("TESTING"):
        encryption = encryption or Fernet.generate_key().decode()
        digest = digest or "test-only-digest-key-" * 3
    if not encryption or not digest:
        raise RuntimeError(
            "Set LOCKED_ENCRYPTION_KEY and LOCKED_DIGEST_KEY; see docs/LOCKED.md"
        )
    catalog = json.loads(
        os.environ.get(
            "LOCKED_TEMPLATES",
            '{"web-example":{"protocol":"web"},"tcp-example":{"protocol":"tcp"}}',
        )
    )
    app.extensions["locked"] = {
        "vault": Vault(encryption, digest),
        "templates": catalog,
    }
    upgrade(plugin_name="locked")
    CHALLENGE_CLASSES["locked"] = TeamLockedChallenge
    app.register_blueprint(bp)
    app.before_request(hooks.before_request)
    app.after_request(hooks.after_request)
    app.teardown_request(hooks.teardown)
    register_admin_plugin_menu_bar("Locked monitoring", "/admin/locked")
    register_admin_plugin_script("/plugins/locked/assets/badge.js")
    register_user_page_menu_bar("Fair Play Record", "fair-play")
    register_user_page_menu_bar("Competition rules", "fair-play/rules")

    @app.cli.command("locked-worker")
    def run_worker():
        from .worker import run

        run()

    @app.cli.command("locked-watchdog")
    def run_watchdog():
        from .watchdog import run

        run()
