"""Serve disposable synthetic completion and cutoff acceptance on loopback."""

import argparse
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from cryptography.fernet import Fernet


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8037)
    parser.add_argument("--open", action="store_true", help="Start with the event open")
    parser.add_argument("--artifacts", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    os.environ["KN1GHTS_ENABLED"] = "true"
    os.environ["LOCKED_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    os.environ["LOCKED_DIGEST_KEY"] = secrets.token_hex(32)
    os.environ.pop("KN1GHTS_END_AT", None)

    from flask import abort

    from CTFd import create_app
    from CTFd.config import ServerConfig
    from CTFd.models import db
    from CTFd.plugins.kn1ghts import config, policy
    from CTFd.plugins.kn1ghts.jobs import process_close
    from CTFd.plugins.kn1ghts.models import RulesRevision

    api = import_module("CTFd.plugins.kn1ghts.api")
    real_now = config.now_utc
    opening = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(seconds=2)
    api.START_AT = policy.START_AT = config.START_AT = opening
    if not args.open:
        config.now_utc = lambda: opening - timedelta(seconds=2)

    with TemporaryDirectory(prefix="kn1ghts-completion-") as directory:
        os.environ["LOCKED_ARTIFACT_ROOT"] = str(Path(directory, "artifacts"))

        class Preview(ServerConfig):
            SQLALCHEMY_DATABASE_URI = (
                "sqlite:///" + Path(directory, "preview.db").as_posix()
            )
            SQLALCHEMY_ENGINE_OPTIONS = {}
            PRESET_ADMIN_NAME = PRESET_ADMIN_EMAIL = PRESET_ADMIN_PASSWORD = None
            PRESET_ADMIN_TOKEN = REDIS_URL = SERVER_NAME = None
            PRESET_CONFIGS = {}
            CACHE_TYPE = "simple"
            UPLOAD_PROVIDER = "filesystem"
            UPLOAD_FOLDER = directory

        app = create_app(Preview)
        with app.app_context():
            db.session.add(RulesRevision(body="Synthetic completion exercise rules."))
            db.session.commit()

        # Fixture controls exist only in this disposable loopback server.
        @app.get("/__completion_fixture/<step>")
        def drive(step):
            if step == "open":
                config.now_utc = real_now
            elif step == "cutoff":
                cutoff = real_now().replace(microsecond=0) + timedelta(seconds=2)
                app.config["KN1GHTS_EVENT_END"] = cutoff
                config.now_utc = lambda: max(cutoff, real_now())
            elif step == "finalize":
                if not process_close():
                    abort(409)
            else:
                abort(404)
            return {"success": True}

        stop = Event()

        def generate_artifacts():
            from CTFd.plugins.locked.worker import process_one

            while not stop.wait(0.25):
                with app.app_context():
                    process_one(kinds=("artifact",))

        worker = Thread(target=generate_artifacts, daemon=True)
        if args.artifacts:
            worker.start()
        try:
            app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)
        finally:
            stop.set()
            if args.artifacts:
                worker.join()


if __name__ == "__main__":
    main()
