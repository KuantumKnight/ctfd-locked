"""Run a local Flask preview with private environment keys loaded before CTFd."""
import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from dotenv import load_dotenv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--env-file", default=".env.locked")
    parser.add_argument("--kn1ghts-fixture", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if not load_dotenv(args.env_file):
        raise SystemExit("Run scripts/locked_init.py before starting the preview")
    from CTFd import create_app

    if args.kn1ghts_fixture:
        from CTFd.config import ServerConfig

        class LocalPreviewConfig(ServerConfig):
            KN1GHTS_LOCAL_PREVIEW = True
            SQLALCHEMY_DATABASE_URI = "sqlite://"
            SQLALCHEMY_ENGINE_OPTIONS = {}
            PRESET_ADMIN_NAME = PRESET_ADMIN_EMAIL = PRESET_ADMIN_PASSWORD = None
            PRESET_ADMIN_TOKEN = None
            PRESET_CONFIGS = {}
            SERVER_NAME = None
            CACHE_TYPE = "simple"
            REDIS_URL = None
            UPLOAD_PROVIDER = "filesystem"

        os.environ["KN1GHTS_ENABLED"] = "true"
        with TemporaryDirectory(prefix="kn1ghts-preview-") as directory:
            LocalPreviewConfig.UPLOAD_FOLDER = directory
            create_app(LocalPreviewConfig).run(
                host="127.0.0.1", port=args.port, debug=False, threaded=True
            )
    else:
        create_app().run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
