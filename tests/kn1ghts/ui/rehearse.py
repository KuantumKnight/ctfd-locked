"""Run KN1GHTS browser rehearsals against fresh, disposable loopback servers."""

import argparse
import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[3]
UI = ROOT / "tests" / "kn1ghts" / "ui"
FLOWS = (
    "native-navigation",
    "auth",
    "completion",
    "fair-play",
    "phone",
    "author",
    "progression",
    "resources-queued",
)


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_for_fixture(origin, process):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("The fixture exited during startup")
        try:
            with urlopen(origin + "/kn1ghts/", timeout=2):
                return
        except (URLError, TimeoutError):
            time.sleep(0.25)
    raise TimeoutError("The fixture did not start on loopback")


def run(flow, browser, evidence):
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    target = evidence / browser / flow
    target.mkdir(parents=True, exist_ok=True)
    env = os.environ | {
        "KN1GHTS_BROWSER": browser,
        "KN1GHTS_ORIGIN": origin,
        "KN1GHTS_SCREENSHOTS": str(target),
        "KN1GHTS_PYTHON": sys.executable,
        "LOCKED_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "LOCKED_DIGEST_KEY": secrets.token_hex(32),
    }
    env.pop("KN1GHTS_END_AT", None)
    fixture = "fair-play-preview.py" if flow == "fair-play" else "completion-preview.py"
    args = [sys.executable, str(UI / fixture), "--port", str(port)]
    if flow in ("phone", "author", "progression", "resources-queued"):
        args.append("--open")
    script = flow
    if flow == "resources-queued":
        script = "resources"
        args.append("--artifacts")
        env["KN1GHTS_QUEUE_ONLY"] = "1"
        env.pop("KN1GHTS_ARTIFACTS_ONLY", None)
    print(f"{browser}: {flow}", flush=True)
    with (target / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen(
            args,
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_for_fixture(origin, server)
            filename = "auth.cjs" if flow == "auth" else f"{script}-live.cjs"
            subprocess.run(["node", str(UI / filename)], cwd=ROOT, env=env, check=True)
        finally:
            server.terminate()
            server.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", choices=("chromium", "firefox"), required=True)
    parser.add_argument("--flow", choices=FLOWS, action="append")
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    for flow in args.flow or FLOWS:
        run(flow, args.browser, args.evidence.resolve())


if __name__ == "__main__":
    main()
