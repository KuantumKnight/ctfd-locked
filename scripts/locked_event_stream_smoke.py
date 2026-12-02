"""Verify existing CTFd SSE alongside API traffic on a disposable HTTPS stack."""

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from time import monotonic

import requests


def open_stream(client, base):
    response = client.get(
        base + "/events",
        headers={"Accept": "text/event-stream"},
        stream=True,
        timeout=10,
    )
    response.raise_for_status()
    assert response.headers["Content-Type"].startswith("text/event-stream")
    assert response.headers["Cache-Control"] == "no-store"
    chunks = response.iter_lines(chunk_size=1)
    assert next(chunks) == b"event:ping"
    return response, chunks


def read_notification(lines):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        if next(lines) == b"event:notification":
            return next(lines)
    raise AssertionError("Notification was not delivered")


def verify_event_streams(admin, base, ca, api, wait_for):
    with requests.Session() as guest:
        guest.trust_env, guest.verify = False, ca
        assert (
            guest.get(
                base + "/events", headers={"Accept": "text/event-stream"}, timeout=5
            ).status_code
            == 403
        )

    expect_starvation = os.environ.get("LOCKED_EXPECT_STREAM_STARVATION") == "1"
    count = 2 if expect_starvation else 6
    with ExitStack() as stack:
        lines = []
        baseline = admin.get(base + "/api/v1/users/me", timeout=5)
        assert baseline.status_code == 200
        for _ in range(count):
            try:
                response, stream = open_stream(admin, base)
            except requests.Timeout:
                if not expect_starvation or not lines:
                    raise
                print(
                    "gthread reproduction: the API was healthy before streaming, then a competing stream timed out with a live stream open."
                )
                return
            stack.callback(response.close)
            lines.append(stream)
        if expect_starvation:
            try:
                admin.get(base + "/api/v1/users/me", timeout=2)
            except requests.Timeout:
                print(
                    "gthread reproduction: two live streams occupied both workers and the API timed out."
                )
                return
            raise AssertionError("The expected gthread starvation did not reproduce")

        def ordinary_api(_):
            with requests.Session() as client:
                client.trust_env, client.verify = False, ca
                client.cookies.update(admin.cookies)
                return client.get(base + "/api/v1/users/me", timeout=5).status_code

        with ThreadPoolExecutor(max_workers=6) as pool:
            assert list(pool.map(ordinary_api, range(12))) == [200] * 12
        marker = "Synthetic stream verification"
        api(
            admin,
            base,
            "/notifications",
            "POST",
            {"title": marker, "content": "Disposable fixture.", "sound": False},
        )
        with ThreadPoolExecutor(max_workers=count) as pool:
            assert all(
                marker.encode() in result
                for result in pool.map(read_notification, lines)
            )
        print(
            "gevent: six authenticated streams received the Redis notification alongside 12 successful API requests."
        )

        subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                ".env.locked",
                "-f",
                "compose.locked.yml",
                "restart",
                "ctfd",
            ],
            check=True,
        )
        for old_stream in lines:
            try:
                for _ in range(18):
                    next(old_stream)
            except (
                StopIteration,
                requests.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ):
                pass
            else:
                raise AssertionError("The old stream survived the platform restart")

    def reconnect():
        try:
            return open_stream(admin, base)
        except (requests.RequestException, StopIteration):
            return None

    response, stream = wait_for(reconnect, bool, seconds=90)
    with response:
        assert next(stream) == b"data:ping"
        assert ordinary_api(0) == 200
    print(
        "gevent: authenticated SSE and ordinary traffic recovered after platform restart."
    )
