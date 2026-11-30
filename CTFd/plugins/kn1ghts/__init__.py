from CTFd.plugins.kn1ghts.api import bootstrap
from CTFd.plugins.kn1ghts.config import configure


def load(app):
    if configure(app):
        app.add_url_rule("/api/v1/kn1ghts/bootstrap", "kn1ghts_bootstrap", bootstrap)
