"""Disposable Compose verification for private delivery, progression and teardown."""
import base64
import json
import secrets
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from urllib.parse import urlencode, urlsplit

import requests

from scripts.locked_stack_smoke import api, nonce, solve_records, wait_for

BASE = "https://localhost:8444"
CA = "deploy/secrets/dev.crt"


def form_nonce(html):
    import re

    match = re.search(r'name="nonce"[^>]*value="([^"]+)"', html)
    return match.group(1) if match else nonce(html)


def browser():
    session = requests.Session()
    session.trust_env, session.verify = False, CA
    return session


def login(name, password):
    session = browser()
    page = session.get(BASE + "/login", timeout=20)
    result = session.post(
        BASE + "/login",
        data={"name": name, "password": password, "nonce": form_nonce(page.text)},
        timeout=20,
        allow_redirects=False,
    )
    assert result.status_code == 302
    session.headers["CSRF-Token"] = nonce(
        session.get(BASE + "/settings", timeout=20).text
    )
    return session


def resources(kind, instance_id):
    action = [
        "docker",
        kind,
        "ls",
        "-q",
        "--filter",
        "label=ctfd.locked=true",
        "--filter",
        f"label=ctfd.instance={instance_id}",
    ]
    if kind == "container":
        action.append("-a")
    return subprocess.check_output(action).strip()


def main():
    admin = browser()
    setup = admin.get(BASE + "/setup", timeout=20)
    assert setup.url.endswith("/setup")
    password = secrets.token_urlsafe(24)
    result = admin.post(
        BASE + "/setup",
        data={
            "name": "smoke-admin",
            "email": "admin@example.test",
            "password": password,
            "ctf_name": "Synthetic teardown",
            "user_mode": "teams",
            "nonce": form_nonce(setup.text),
        },
        timeout=20,
        allow_redirects=False,
    )
    assert result.status_code == 302
    admin = login("smoke-admin", password)

    team = api(
        admin, BASE, "/teams", "POST", {"name": "smoke-team", "password": password}
    )
    user = api(
        admin,
        BASE,
        "/users",
        "POST",
        {
            "name": "player",
            "email": "player@example.test",
            "password": password,
            "verified": True,
        },
    )
    api(admin, BASE, f"/teams/{team['id']}/members", "POST", {"user_id": user["id"]})
    player = login("player", password)
    rules = api(player, BASE, "/kn1ghts/rules")
    api(
        player,
        BASE,
        "/kn1ghts/rules/accept",
        "POST",
        {"revision_id": rules["revision_id"]},
    )
    mate_user = api(
        admin,
        BASE,
        "/users",
        "POST",
        {
            "name": "mate",
            "email": "mate@example.test",
            "password": password,
            "verified": True,
        },
    )
    api(
        admin,
        BASE,
        f"/teams/{team['id']}/members",
        "POST",
        {"user_id": mate_user["id"]},
    )
    mate = login("mate", password)
    api(
        mate,
        BASE,
        "/kn1ghts/rules/accept",
        "POST",
        {"revision_id": rules["revision_id"]},
    )
    second_team = api(
        admin, BASE, "/teams", "POST", {"name": "second-team", "password": password}
    )
    second_user = api(
        admin,
        BASE,
        "/users",
        "POST",
        {
            "name": "second",
            "email": "second@example.test",
            "password": password,
            "verified": True,
        },
    )
    api(
        admin,
        BASE,
        f"/teams/{second_team['id']}/members",
        "POST",
        {"user_id": second_user["id"]},
    )
    second = login("second", password)
    api(
        second,
        BASE,
        "/kn1ghts/rules/accept",
        "POST",
        {"revision_id": rules["revision_id"]},
    )
    roster = api(player, BASE, "/kn1ghts/team")
    assert roster["name"] == "smoke-team"
    assert [slot["name"] for slot in roster["members"]] == ["player", "mate"]
    directory = api(player, BASE, "/kn1ghts/teams")
    assert directory["items"] == [{"name": "second-team", "rank": None, "score": 0}]
    route = "/kn1ghts/staff/announcements"
    with second.get(
        BASE + "/events",
        headers={"Accept": "text/event-stream"},
        stream=True,
        timeout=12,
    ) as stream:
        events = stream.iter_lines(chunk_size=1)
        assert next(events) == b"event:ping"
        announcement = {
            "title": "Synthetic update",
            "body": "Private marker",
            "severity": "warning",
            "audience": "team",
            "team_id": team["id"],
            "command_key": "test-team-update",
        }
        accepted = api(admin, BASE, route, "POST", announcement)
        assert api(admin, BASE, route, "POST", announcement)["id"] == accepted["id"]
        inbox = "/kn1ghts/announcements"
        assert api(player, BASE, inbox)["unread_count"] == 1
        assert api(mate, BASE, inbox)["unread_count"] == 1
        assert api(second, BASE, inbox)["items"] == []
        mark_read = f"/kn1ghts/announcements/{accepted['id']}/read"
        response = second.post(
            BASE + "/api/v1" + mark_read, json={"revision": 1}, timeout=10
        )
        assert response.status_code == 404
        assert (
            api(player, BASE, mark_read, "POST", {"revision": 1})["unread_count"] == 0
        )
        assert (
            api(player, BASE, mark_read, "POST", {"revision": 1})["unread_count"] == 0
        )
        assert api(mate, BASE, inbox)["unread_count"] == 1
        assert [next(events), next(events), next(events)] == [
            b"data:ping",
            b"",
            b"event:ping",
        ]
    print(
        "Docker phone passed: own-team slots, safe directory, two-team inbox, repeat reads, and no private SSE notification."
    )
    ids = []
    for idx in range(5):
        challenge = {
            "name": f"Synthetic stage {idx+1}",
            "category": "Smoke",
            "description": "Fixture only",
            "value": 10,
            "state": "visible",
            "type": "standard",
        }
        if idx == 0:
            challenge.update(
                type="locked",
                manifest={
                    "template": "web-example",
                    "protocol": "web",
                    "generator": "forensic-v1",
                },
            )
        ids.append(api(admin, BASE, "/challenges", "POST", challenge)["id"])
    wave = api(
        admin,
        BASE,
        "/kn1ghts/staff/missions",
        "POST",
        {
            "slug": "withdrawal",
            "title": "Synthetic wave",
            "sections": [
                {"heading": "Opening", "body": "<p>Fixture briefing.</p>"},
                {
                    "heading": "SCOPED DOSSIER MARKER",
                    "body": "Authorized after first solve.",
                    "release": {"stage": 2, "state": "available"},
                    "assets": [
                        {
                            "kind": "attachment",
                            "label": "Field notes",
                            "filename": "field-notes.txt",
                            "media_type": "application/octet-stream",
                            "content_base64": base64.b64encode(
                                b"Disposable scoped data"
                            ).decode(),
                        }
                    ],
                },
            ],
            "stages": [
                {"ordinal": idx, "challenge_id": challenge_id}
                for idx, challenge_id in enumerate(ids, 1)
            ],
        },
    )
    endpoint = f"/kn1ghts/staff/waves/{wave['wave_id']}/command"

    def command(action, version):
        return api(
            admin,
            BASE,
            endpoint,
            "POST",
            {
                "action": action,
                "expected_version": version,
                "command_key": action,
                "reason": "Disposable smoke",
            },
        )

    path = f"/locked/challenges/{ids[0]}/instance"
    assert player.get(BASE + "/api/v1" + path, timeout=20).status_code == 404
    state = command("publish", wave["version"])
    dossier_endpoint = "/kn1ghts/missions/withdrawal"
    for user in (player, second):
        initial = api(user, BASE, dossier_endpoint)
        assert set(initial) == {
            "state",
            "title",
            "slug",
            "revision",
            "progress_revision",
            "sections",
            "stages",
        }
        assert initial["sections"] == [
            {
                "id": 1,
                "heading": "Opening",
                "body": "Fixture briefing.",
                "asset_ids": [],
            }
        ]
        assert (
            "SCOPED DOSSIER MARKER" not in user.get(BASE + "/kn1ghts/", timeout=20).text
        )
    artifact_path = f"/locked/challenges/{ids[0]}/artifact"
    compose = [
        "docker",
        "compose",
        "--env-file",
        ".env.locked",
        "-f",
        "compose.locked.yml",
        "--profile",
        "runner",
    ]
    subprocess.run(compose + ["stop", "worker"], check=True)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            statuses = list(
                pool.map(
                    lambda user: api(user, BASE, artifact_path, "POST", {}),
                    [player, mate, second],
                )
            )
        assert all(row["status"] == "queued" for row in statuses)
    finally:
        subprocess.run(compose + ["start", "worker"], check=True)
    artifact_urls = [
        BASE
        + wait_for(
            lambda: api(user, BASE, artifact_path), lambda row: row["status"] == "ready"
        )["download"]
        for user in (player, second)
    ]
    assert artifact_urls[0] != artifact_urls[1]
    first, other = [
        user.get(url, timeout=20) for user, url in zip((player, second), artifact_urls)
    ]
    for download in (first, other):
        assert download.status_code == 200
        assert download.headers["Cache-Control"] == "no-store"
        assert "ETag" not in download.headers
    assert first.content != other.content
    assert mate.get(artifact_urls[0], timeout=20).content == first.content
    for unauthorized in (second, browser()):
        denial = unauthorized.get(artifact_urls[0], timeout=20, allow_redirects=False)
        assert denial.status_code in (401, 404)
        assert (
            denial.headers["Cache-Control"] == "no-store"
            and first.content not in denial.content
        )
    print(
        "Docker artifact isolation passed through the HTTPS proxy with two teams and a shared-team session."
    )

    print(
        "Docker worker restart passed: queued artifact jobs survived worker downtime."
    )

    with ThreadPoolExecutor(max_workers=3) as pool:
        requested = list(
            pool.map(
                lambda user: api(user, BASE, path, "POST", {}), [player, mate, second]
            )
        )
    assert requested[0]["id"] == requested[1]["id"] != requested[2]["id"]
    second_id = wait_for(
        lambda: api(second, BASE, path), lambda row: row["status"] == "running"
    )["id"]
    stop = f"/locked/instances/{second_id}/stop"
    for _ in range(2):
        assert api(second, BASE, stop, "POST", {})["status"] in ("stopping", "stopped")
    wait_for(lambda: api(second, BASE, path), lambda row: row["status"] == "stopped")
    assert not resources("container", second_id) and not resources("network", second_id)
    print(
        "Docker stop passed: two stop requests removed the second team's container and network."
    )
    instance = wait_for(
        lambda: api(player, BASE, path), lambda row: row["status"] == "running"
    )
    instance_id = instance["id"]
    assert resources("container", instance_id) and resources("network", instance_id)
    grant = api(player, BASE, f"/locked/instances/{instance_id}/ticket", "POST", {})
    parsed = urlsplit(grant["gateway"])
    with tempfile.TemporaryDirectory() as tmp:
        cookie = str(Path(tmp) / "cookie")
        curl = [
            "curl",
            "--silent",
            "--show-error",
            "--noproxy",
            "*",
            "--max-time",
            "20",
            "--cacert",
            CA,
            "--resolve",
            f"{parsed.hostname}:{parsed.port}:127.0.0.1",
            "--cookie-jar",
            cookie,
            "--cookie",
            cookie,
            "--output",
            "/dev/null",
            "--write-out",
            "%{http_code}",
        ]
        opened = subprocess.check_output(
            curl + ["--data-binary", "@-", grant["gateway"] + "/_locked/open"],
            input=urlencode({"ticket": grant["ticket"]}).encode(),
        )
        assert opened in (b"302", b"303"), opened
        assert (
            subprocess.check_output(
                curl + ["--data-binary", "@-", grant["gateway"] + "/_locked/open"],
                input=urlencode({"ticket": grant["ticket"]}).encode(),
            )
            == b"401"
        )
        evidence = curl + [grant["gateway"] + "/evidence"]
        evidence_data = Path(tmp) / "evidence.json"
        download = [
            str(evidence_data) if item == "/dev/null" else item for item in evidence
        ]
        headers = Path(tmp) / "headers"
        assert (
            subprocess.check_output(download + ["--dump-header", str(headers)])
            == b"200"
        )
        assert "cache-control: no-store" in headers.read_text().lower()
        flag = solve_records(json.loads(evidence_data.read_bytes()))
        barrier = Barrier(2)

        def attempt(native):
            barrier.wait(timeout=10)
            if native:
                return api(
                    player,
                    BASE,
                    "/challenges/attempt",
                    "POST",
                    {
                        "challenge_id": ids[0],
                        "submission": flag,
                        "command_key": "native",
                    },
                )
            return api(
                mate,
                BASE,
                f"/kn1ghts/stages/{ids[0]}/attempt",
                "POST",
                {"submission": flag, "command_key": "immersive"},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, [True, False]))
        assert sorted(row["status"] for row in outcomes) == [
            "already_solved",
            "correct",
        ]
        case = api(mate, BASE, "/kn1ghts/missions/withdrawal")
        assert case["stages"] == [
            {"ordinal": 1, "state": "solved", "challenge_ref": ids[0]},
            {"ordinal": 2, "state": "available", "challenge_ref": ids[1]},
        ]
        assert (
            player.get(BASE + f"/api/v1/challenges/{ids[2]}", timeout=20).status_code
            == 404
        )
        print(
            "Docker progression passed: concurrent native and immersive Locked solves scored once and opened the next stage."
        )

        reference = case["assets"][0]
        route = BASE + reference["url"]
        authorized = player.get(route, timeout=20)
        assert authorized.content == b"Disposable scoped data"
        assert authorized.headers["Cache-Control"] == "no-store"
        assert (
            authorized.headers["Content-Disposition"]
            == "attachment; filename=field-notes.txt"
        )
        assert second.get(route, timeout=20).status_code == 404
        assert "assets" not in api(second, BASE, dossier_endpoint)
        print(
            "Docker scoped dossier passed: sanitized briefing, stage-scoped bytes and two-team isolation."
        )
        assert command("withdraw", state["version"])["state"] == "withdrawn"
        assert player.get(BASE + "/api/v1" + path, timeout=20).status_code == 404
        assert subprocess.check_output(evidence + ["--dump-header", str(headers)]) in (
            b"401",
            b"403",
            b"404",
        )
        assert "cache-control: no-store" in headers.read_text().lower()
        assert player.get(artifact_urls[0], timeout=20).status_code == 404
        assert player.get(route, timeout=20).status_code == 404
        wait_for(
            lambda: (
                resources("container", instance_id),
                resources("network", instance_id),
            ),
            lambda remaining: not any(remaining),
        )
    print(
        "Docker wave teardown passed: existing gateway cookie denied and container/network removed."
    )


if __name__ == "__main__":
    main()
