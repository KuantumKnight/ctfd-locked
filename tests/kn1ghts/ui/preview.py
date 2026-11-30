"""Render the actual plugin templates in a local, synthetic UI harness."""

import json
import sys
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[3] / "CTFd/plugins/kn1ghts"
STATIC_URL = "/kn1ghts/static"
ROUTES = {
    "auth.register": "/register",
    "auth.login": "/login",
    "auth.logout": "/logout",
    "scoreboard.listing": "/scoreboard",
    "challenges.listing": "/challenges",
}


def render():
    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        autoescape=select_autoescape(),
    )

    def url_for(endpoint, **kwargs):
        if endpoint == "kn1ghts.static":
            return f"{STATIC_URL}/{kwargs['filename']}"
        return ROUTES[endpoint]

    env.globals.update(
        url_for=url_for, authed=lambda: False, registration_visible=lambda: True
    )
    return env.get_template("kn1ghts/shell.html").render()


def mock_bootstrap():
    return {
        "success": True,
        "data": {
            "event": {
                "name": "KN1GHTS synthetic preview",
                "start_at": "2026-12-27T03:30:00Z",
                "end_at": None,
                "server_now": datetime.now(timezone.utc).isoformat(),
                "state": "upcoming",
            },
        },
    }


class Preview(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "static"), **kwargs)

    def send_content(self, content, mime):
        data = content.encode()
        self.send_response(200)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/kn1ghts/"):
            self.send_content(render(), "text/html")
        elif path == "/api/v1/kn1ghts/bootstrap":
            self.send_content(json.dumps(mock_bootstrap()), "application/json")
        elif path.startswith(STATIC_URL + "/"):
            self.path = path.removeprefix(STATIC_URL)
            super().do_GET()
        else:
            self.send_error(404)


if __name__ == "__main__":
    if sys.argv[1:] == ["--render"]:
        print(render())
    else:
        print("Synthetic preview: http://127.0.0.1:8002/kn1ghts/ and #room", flush=True)
        ThreadingHTTPServer(("127.0.0.1", 8002), Preview).serve_forever()
