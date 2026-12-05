from pathlib import Path

from CTFd.models import db
from CTFd.plugins import register_plugin_script
from CTFd.plugins.kn1ghts.api import api
from CTFd.plugins.kn1ghts.author_routes import author_api
from CTFd.plugins.kn1ghts.config import configure
from CTFd.plugins.kn1ghts.models import CompletionPolicy, EventClosure, RulesRevision
from CTFd.plugins.kn1ghts.onboarding import active_rules, publish_rules
from CTFd.plugins.kn1ghts.policy import protect_participant_routes, protect_response
from CTFd.plugins.kn1ghts.projections import shell
from CTFd.plugins.migrations import upgrade

api.register_blueprint(author_api)


def load(app):
    if configure(app):
        app.config["KN1GHTS_EVENT_ENABLED"] = True
        upgrade(plugin_name="kn1ghts")
        if (
            db.engine.dialect.name == "sqlite"
            and db.session.get(CompletionPolicy, 1) is None
        ):
            db.session.add(
                CompletionPolicy(
                    id=1, version=0, requirement_set=[], final_release=False
                )
            )
            db.session.commit()
        if (
            db.engine.dialect.name == "sqlite"
            and db.session.get(EventClosure, 1) is None
        ):
            db.session.add(EventClosure(id=1))
            db.session.commit()
        if app.config.get("KN1GHTS_LOCAL_PREVIEW") is True and active_rules() is None:
            db.session.add(
                RulesRevision(
                    body="Synthetic preview rules. Respect other participants."
                )
            )
            db.session.commit()
        app.cli.add_command(publish_rules)
        app.register_blueprint(api)
        app.register_blueprint(shell)
        native_phone = "js/native-phone.js"
        if (Path(shell.static_folder) / native_phone).is_file():
            script = f"/kn1ghts/static/{native_phone}"
            register_plugin_script(
                script if app.config["APPLICATION_ROOT"] == "/" else script.lstrip("/")
            )
        app.before_request(protect_participant_routes)
        app.after_request(protect_response)
