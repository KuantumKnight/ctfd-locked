"""TCP authoring example with the same decoding work for every team."""
import json
import os
import socketserver

from evidence import evidence


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        body = json.dumps(
            evidence(os.environ["LOCKED_FLAG"], os.environ["LOCKED_SEED"])
        ).encode()
        self.request.sendall(
            b"Find the flag hidden in these encoded evidence records.\n" + body + b"\n"
        )


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("0.0.0.0", 9000), Handler) as server:
        server.serve_forever()
