"""Run a local Flask preview with private environment keys loaded before CTFd."""
import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--env-file", default=".env.locked")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if not load_dotenv(args.env_file):
        raise SystemExit("Run scripts/locked_init.py before starting the preview")
    from CTFd import create_app

    create_app().run(host="127.0.0.1", port=args.port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
