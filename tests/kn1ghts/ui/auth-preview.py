"""Render the KN1GHTS forms with real CTFd template helpers for browser tests."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from flask import render_template, session

from tests.helpers import create_ctfd, destroy_ctfd


def main():
    template = sys.argv[1]
    if template not in {"login", "register", "onboarding", "dossier", "waves"}:
        raise ValueError("Unknown UI fixture")
    os.environ["KN1GHTS_ENABLED"] = "true"
    app = create_ctfd(enable_plugins=True)
    try:
        with app.test_request_context():
            if template == "waves":
                session["nonce"] = "ui-fixture-nonce"
                print(render_template("kn1ghts/admin.html"))
            elif template in {"onboarding", "dossier"}:
                app.jinja_env.globals["authed"] = lambda: True
                session["nonce"] = "ui-fixture-nonce"
                print(
                    render_template(
                        "kn1ghts/shell.html",
                        kn1ghts_onboarding=template == "onboarding",
                    )
                )
            else:
                print(render_template(f"kn1ghts/{template}.html"))
    finally:
        destroy_ctfd(app)


if __name__ == "__main__":
    main()
