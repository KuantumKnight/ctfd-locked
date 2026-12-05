"""Exercise a disposable Compose stack through real HTTP, worker, runner and gateway calls."""
import argparse
import base64
import io
import json
import math
import re
import secrets
import subprocess
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests


def nonce(html):
    match = re.search(r"['\"]csrfNonce['\"]\s*:\s*['\"]([^'\"]+)", html)
    if not match:
        raise RuntimeError("Session CSRF nonce was not found")
    return match.group(1)


def api(session, base, path, method="GET", data=None):
    response = session.request(
        method, base + "/api/v1" + path, json=data, timeout=30, allow_redirects=False
    )
    if not response.ok or response.is_redirect:
        raise RuntimeError(f"API {path} returned HTTP {response.status_code}")
    try:
        result = response.json()
    except requests.exceptions.JSONDecodeError as exc:
        content_type = response.headers.get("Content-Type", "unspecified")
        raise RuntimeError(
            f"API {path} returned HTTP {response.status_code}, "
            f"content type {content_type}, instead of JSON"
        ) from exc
    if not result.get("success"):
        raise RuntimeError(f"API {path} failed")
    return result["data"]


def sign_in(base, ca, name, password):
    client = requests.Session()
    client.trust_env = False
    client.verify = ca
    page = client.get(base + "/login", timeout=20)
    page.raise_for_status()
    credentials = {"name": name, "password": password, "nonce": nonce(page.text)}
    result = client.post(
        base + "/login", data=credentials, timeout=20, allow_redirects=False
    )
    if result.status_code == 429:
        # The disposable test sends all team logins from one IP.
        time.sleep(5)
        result = client.post(
            base + "/login", data=credentials, timeout=20, allow_redirects=False
        )
    if not result.is_redirect:
        raise RuntimeError(f"Login for {name} failed with HTTP {result.status_code}")

    page = client.get(base + "/challenges", timeout=20)
    page.raise_for_status()
    client.headers["CSRF-Token"] = nonce(page.text)
    api(client, base, "/users/me")
    return client


def wait_for(action, ready, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = action()
        if ready(result):
            return result
        time.sleep(0.5)
    raise RuntimeError("Asynchronous lifecycle timed out")


def solve_records(records):
    flags = [base64.b64decode(item["payload"]).decode() for item in records]
    flags = [flag for flag in flags if flag.startswith("CTF{")]
    if len(flags) != 1:
        raise RuntimeError("Example content did not contain exactly one solvable flag")
    return flags[0]


def web_evidence(grant, ca):
    # Route development wildcard DNS to loopback without changing hosts files.
    from urllib.parse import urlencode, urlsplit

    parsed = urlsplit(grant["gateway"])
    with tempfile.TemporaryDirectory() as directory:
        cookies = str(Path(directory) / "cookies")
        common = [
            "curl",
            "--silent",
            "--show-error",
            "--fail",
            "--noproxy",
            "*",
            "--max-time",
            "20",
            "--cacert",
            ca,
            "--resolve",
            f"{parsed.hostname}:{parsed.port or 443}:127.0.0.1",
            "--cookie-jar",
            cookies,
            "--cookie",
            cookies,
        ]
        subprocess.run(
            common + ["--data-binary", "@-", grant["gateway"] + "/_locked/open"],
            input=urlencode({"ticket": grant["ticket"]}).encode(),
            check=True,
            capture_output=True,
        )
        evidence_path = Path(directory) / "evidence.json"
        evidence = subprocess.run(
            common
            + [
                "--output",
                str(evidence_path),
                "--write-out",
                "%{http_code}",
                grant["gateway"] + "/evidence",
            ],
            capture_output=True,
        )
        if evidence.returncode:
            raise RuntimeError(
                "Gateway evidence request failed with HTTP "
                + (evidence.stdout.decode(errors="replace") or "unknown")
            )
        return solve_records(json.loads(evidence_path.read_bytes()))


def mixed_load(args, clients, flags, downloads, challenge, web):
    """Measure completed workflows through the disposable TLS edge."""

    def register(index):
        with requests.Session() as client:
            client.trust_env = False
            client.verify = args.ca
            page = client.get(args.base + "/register", timeout=20)
            page.raise_for_status()
            response = client.post(
                args.base + "/register",
                data={
                    "name": f"rehearsal-{index}",
                    "email": f"rehearsal-{index}@example.test",
                    "password": secrets.token_urlsafe(24),
                    "nonce": nonce(page.text),
                },
                allow_redirects=False,
                timeout=20,
            )
            assert (
                response.is_redirect
            ), f"Registration returned HTTP {response.status_code}"
            assert api(client, args.base, "/users/me")["name"] == f"rehearsal-{index}"

    def download(index):
        client = clients[index]
        start = time.monotonic()
        response = client.get(args.base + downloads[index], timeout=20)
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            assert (
                solve_records(json.loads(archive.read("events.json"))) == flags[index]
            )
        return time.monotonic() - start

    def download_and_submit(index):
        downloaded = download(index)
        client = clients[index]
        started = time.monotonic()
        assert (
            api(
                client,
                args.base,
                "/challenges/attempt",
                "POST",
                {"challenge_id": challenge, "submission": flags[index]},
            )["status"]
            == "correct"
        )
        return {
            "download": downloaded,
            "submission": time.monotonic() - started,
        }

    def provision(index):
        client = clients[index]
        path = f"/locked/challenges/{web}/instance"
        api(client, args.base, path, "POST", {})
        instance = wait_for(
            lambda: api(client, args.base, path),
            lambda row: row["status"] == "running",
        )
        ready = time.monotonic()
        api(client, args.base, f"/locked/instances/{instance['id']}/stop", "POST", {})
        wait_for(
            lambda: api(client, args.base, path),
            lambda row: row["status"] == "stopped",
        )
        return ready

    samples = {"registration": [], "download": [], "submission": [], "provision": []}
    errors = []

    def timed(operation, run, index):
        start = time.monotonic()
        result = run(index)
        if operation == "provision":
            return {operation: result - start}
        if operation == "registration":
            return {operation: time.monotonic() - start}
        return result

    # Reserve distinct sessions for instance requests while other clients score.
    # Eight registrations fit inside the native single-IP registration window.
    started = time.monotonic()
    provision_count = min(args.provision_clients, len(clients) - 2)
    with ThreadPoolExecutor(max_workers=args.clients) as pool:
        futures = {
            pool.submit(timed, operation, run, index): operation
            for operation, run, indexes in (
                ("provision", provision, range(provision_count)),
                ("registration", register, range(args.registration_burst)),
                (
                    "download_and_submit",
                    download_and_submit,
                    range(provision_count, len(clients) - 1),
                ),
            )
            for index in indexes
        }
        for future in as_completed(futures):
            try:
                for name, duration in future.result().items():
                    samples[name].append(duration)
            except (AssertionError, RuntimeError, requests.RequestException) as error:
                errors.append(
                    {"operation": futures[future], "type": type(error).__name__}
                )
    elapsed = time.monotonic() - started
    metrics = {
        name: {
            "completed": len(values),
            "completed_per_second": round(len(values) / elapsed, 3),
            "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1] * 1000)
            if values
            else None,
        }
        for name, values in samples.items()
    }
    report = {
        "concurrency_limit": args.clients,
        "elapsed_seconds": round(elapsed, 3),
        "workflow_error_rate": round(len(errors) / len(futures), 4),
        "errors": errors,
        "workflows": metrics,
    }
    Path("locked-mixed-load.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    assert not errors, "Mixed synthetic workload failed; see locked-mixed-load.json"
    if args.duration:
        deadline = time.monotonic() + args.duration

        def sustain(index):
            timings = []
            failures = 0
            while time.monotonic() < deadline:
                try:
                    timings.append(download(index))
                except (
                    AssertionError,
                    ValueError,
                    zipfile.BadZipFile,
                    requests.RequestException,
                ):
                    failures += 1
            return timings, failures

        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=args.clients) as pool:
            outcomes = list(pool.map(sustain, range(min(args.clients, len(clients)))))
        durations = sorted(duration for timings, _ in outcomes for duration in timings)
        failures = sum(failed for _, failed in outcomes)
        elapsed = time.monotonic() - started
        attempts = len(durations) + failures
        sustained = {
            "completed": len(durations),
            "failed": failures,
            "error_rate": round(failures / attempts, 4) if attempts else None,
            "elapsed_seconds": round(elapsed, 3),
            "completed_per_second": round(len(durations) / elapsed, 3),
            "p95_ms": round(durations[math.ceil(0.95 * len(durations)) - 1] * 1000)
            if durations
            else None,
        }
        report["sustained_downloads"] = sustained
        Path("locked-mixed-load.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(sustained))
        assert attempts and not failures, "Sustained download rehearsal failed"
    return provision_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="https://localhost:8444")
    parser.add_argument("--ca", default="deploy/secrets/dev.crt")
    parser.add_argument("--teams", type=int, default=100)
    parser.add_argument("--clients", type=int, default=16)
    parser.add_argument("--registration-burst", type=int, default=8)
    parser.add_argument("--provision-clients", type=int, default=4)
    parser.add_argument(
        "--duration",
        type=float,
        default=0,
        help="Sustained download seconds after the mixed burst",
    )
    args = parser.parse_args()
    if not (
        1 <= args.clients <= 128
        and 0 <= args.registration_burst <= 10
        and 0 <= args.provision_clients < args.clients
        and 0 <= args.duration <= 900
    ):
        parser.error(
            "Use 1–128 clients, 0–10 registrations, fewer provisioning clients than total clients, and 0–900 seconds"
        )
    if not 4 <= args.teams <= 1000 or args.base != "https://localhost:8444":
        parser.error(
            "This test only supports the local disposable development stack and 4–1000 teams"
        )
    started = time.monotonic()
    admin = requests.Session()
    admin.trust_env = False
    admin.verify = args.ca
    page = admin.get(args.base + "/setup", timeout=20)
    if "/setup" not in page.url:
        raise RuntimeError(
            "Refusing to modify a platform that has already completed setup"
        )
    password = secrets.token_urlsafe(24)
    admin.post(
        args.base + "/setup",
        data={
            "ctf_name": "Disposable Locked validation",
            "ctf_description": "CI only",
            "name": "smoke-admin",
            "email": "admin@example.test",
            "password": password,
            "user_mode": "teams",
            "nonce": nonce(page.text),
        },
        timeout=30,
    )
    admin = sign_in(args.base, args.ca, "smoke-admin", password)
    challenge = api(
        admin,
        args.base,
        "/challenges",
        "POST",
        {
            "name": "Personalized smoke evidence",
            "value": 100,
            "description": "Decode the evidence records",
            "category": "forensics",
            "type": "locked",
            "state": "visible",
            "manifest": {"generator": "forensic-v1"},
        },
    )["id"]
    clients, flags, team_ids, downloads = [], [], [], []
    for index in range(args.teams):
        name = f"smoke-{index}"
        team = api(
            admin,
            args.base,
            "/teams",
            "POST",
            {"name": name, "email": f"team-{index}@example.test", "password": password},
        )
        user = api(
            admin,
            args.base,
            "/users",
            "POST",
            {
                "name": name,
                "email": f"user-{index}@example.test",
                "password": password,
                "verified": True,
            },
        )
        api(
            admin,
            args.base,
            f"/teams/{team['id']}/members",
            "POST",
            {"user_id": user["id"]},
        )
        client = sign_in(args.base, args.ca, name, password)
        path = f"/locked/challenges/{challenge}/artifact"
        api(client, args.base, path, "POST", {})
        artifact = wait_for(
            lambda client=client, path=path: api(client, args.base, path),
            lambda row: row["status"] == "ready",
        )
        response = client.get(args.base + artifact["download"], timeout=20)
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            flag = solve_records(json.loads(archive.read("events.json")))
        clients.append(client)
        flags.append(flag)
        team_ids.append(team["id"])
        downloads.append(artifact["download"])
    assert len(set(flags)) == args.teams

    def score(item):
        client, flag = item
        return api(
            client,
            args.base,
            "/challenges/attempt",
            "POST",
            {"challenge_id": challenge, "submission": flag},
        )["status"]

    web = api(
        admin,
        args.base,
        "/challenges",
        "POST",
        {
            "name": "Private web smoke",
            "description": "Decode evidence",
            "value": 100,
            "category": "web",
            "type": "locked",
            "state": "visible",
            "manifest": {"template": "web-example", "protocol": "web"},
        },
    )["id"]
    provision_count = mixed_load(args, clients, flags, downloads, challenge, web)
    for index in range(provision_count):
        assert score((clients[index], flags[index])) == "correct"
    target = clients[-1]
    for flag in flags[:3]:
        assert (
            api(
                target,
                args.base,
                "/challenges/attempt",
                "POST",
                {"challenge_id": challenge, "submission": flag},
            )["status"]
            == "incorrect"
        )
    assert api(target, args.base, "/locked/restriction")["restricted"]
    blocked = target.post(
        args.base + "/api/v1/challenges/attempt",
        json={"challenge_id": challenge, "submission": flags[-1]},
        timeout=20,
    )
    assert blocked.status_code == 423
    assert (
        api(target, args.base, f"/locked/challenges/{challenge}/artifact")["status"]
        == "ready"
    )
    api(admin, args.base, f"/locked/admin/teams/{team_ids[-1]}/release", "POST", {})
    assert (
        api(
            target,
            args.base,
            "/challenges/attempt",
            "POST",
            {"challenge_id": challenge, "submission": flags[-1]},
        )["status"]
        == "correct"
    )
    path = f"/locked/challenges/{web}/instance"
    api(clients[0], args.base, path, "POST", {})
    instance = wait_for(
        lambda: api(clients[0], args.base, path), lambda row: row["status"] == "running"
    )
    grant = api(
        clients[0], args.base, f"/locked/instances/{instance['id']}/ticket", "POST", {}
    )
    flag = web_evidence(grant, args.ca)
    assert (
        api(
            clients[0],
            args.base,
            "/challenges/attempt",
            "POST",
            {"challenge_id": web, "submission": flag},
        )["status"]
        == "correct"
    )
    api(clients[0], args.base, f"/locked/instances/{instance['id']}/stop", "POST", {})
    wait_for(
        lambda: api(clients[0], args.base, path), lambda row: row["status"] == "stopped"
    )
    assert api(admin, args.base, "/locked/records") == []
    if __package__:
        from .locked_event_stream_smoke import verify_event_streams
    else:
        from locked_event_stream_smoke import verify_event_streams

    verify_event_streams(admin, args.base, args.ca, api, wait_for)
    print(
        f"Full stack: {args.teams} teams, private downloads/scoring, restriction/release and HTTPS web gateway verified in {time.monotonic()-started:.1f}s"
    )


if __name__ == "__main__":
    main()
