"""Serve the real EPIC-09 routes with disposable browser-acceptance records."""

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8036)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    os.environ["KN1GHTS_ENABLED"] = "true"
    from CTFd import create_app
    from CTFd.config import ServerConfig
    from CTFd.models import Admins, Awards, Challenges, Solves, Teams, Users, db
    from CTFd.plugins.locked.models import Incident
    from CTFd.utils import set_config

    with TemporaryDirectory(prefix="kn1ghts-fair-play-") as directory:

        class Preview(ServerConfig):
            KN1GHTS_LOCAL_PREVIEW = True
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
            for key, value in {
                "setup": True,
                "ctf_name": "KN1GHTS Fair Play",
                "ctf_theme": "core",
                "user_mode": "teams",
                "score_visibility": "public",
                "account_visibility": "public",
                "challenge_visibility": "public",
            }.items():
                set_config(key, value)
            db.session.add_all(
                Admins(
                    name=name, email=name + "@example.test", password="training-only"
                )
                for name in ("case-owner", "case-reviewer")
            )
            alpha, bravo = Teams(name="Alpha Bureau"), Teams(name="Bravo Bureau")
            teams = [alpha, bravo] + [
                Teams(name=f"Training Office {index:02d}") for index in range(1, 28)
            ]
            db.session.add_all(teams)
            db.session.flush()
            affected = Users(
                name="alpha-agent",
                email="alpha@example.test",
                password="training-only",
                team_id=alpha.id,
            )
            outside = Users(
                name="bravo-agent",
                email="bravo@example.test",
                password="training-only",
                team_id=bravo.id,
            )
            challenge = Challenges(
                name="Synthetic accepted case", state="visible", value=100
            )
            db.session.add_all([affected, outside, challenge])
            db.session.flush()
            settled = datetime.utcnow() - timedelta(minutes=2)
            db.session.add(
                Solves(
                    team_id=alpha.id,
                    user_id=affected.id,
                    challenge_id=challenge.id,
                    date=settled,
                    ip="192.0.2.123",
                    provided="synthetic-private-solve",
                )
            )
            for index, team in enumerate(teams[1:]):
                db.session.add(
                    Awards(
                        team_id=team.id,
                        name="Synthetic points",
                        value=90 if index == 0 else 50,
                        date=settled,
                    )
                )
            for team in (alpha, bravo, bravo):
                db.session.add(
                    Incident(
                        team_id=team.id,
                        challenge_id=challenge.id,
                        category="foreign_flag",
                        severity="high",
                        confidence="report",
                        explanation="PRIVATE EVIDENCE",
                        alternative="Synthetic alternate explanation",
                        evidence=[123],
                        status="confirmed",
                    )
                )
            db.session.commit()
        app.run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
