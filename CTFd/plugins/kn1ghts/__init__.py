from CTFd.plugins.kn1ghts import onboarding  # noqa: F401
from CTFd.plugins.kn1ghts.api import bootstrap
from CTFd.plugins.kn1ghts.config import configure
from CTFd.plugins.kn1ghts.projections import shell


def load(app):
    if configure(app):
        app.config["KN1GHTS_EVENT_ENABLED"] = True
        app.add_url_rule("/api/v1/kn1ghts/bootstrap", "kn1ghts_bootstrap", bootstrap)
        app.register_blueprint(shell)
