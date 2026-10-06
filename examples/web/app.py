"""Authoring example: inspect and decode your team's evidence records."""
import base64
import hashlib
import json
import os
import random
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def evidence(flag, seed):
    target = random.Random(seed).randrange(20, 80)
    return [
        {
            "sequence": n,
            "encoding": "base64",
            "payload": base64.b64encode(
                (
                    flag
                    if n == target
                    else hashlib.sha256(f"{seed}:{n}".encode()).hexdigest()
                ).encode()
            ).decode(),
        }
        for n in range(100)
    ]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/evidence":
            body = json.dumps(
                evidence(os.environ["LOCKED_FLAG"], os.environ["LOCKED_SEED"])
            ).encode()
            content_type = "application/json"
        else:
            body = b'<!doctype html><title>Team evidence</title><h1>Team evidence</h1><p>Find the flag hidden in the encoded records.</p><a href="/evidence">Download evidence</a>'
            content_type = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
