"""Disposable Compose verification for real runner teardown after wave withdrawal."""
import secrets
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests

from scripts.locked_stack_smoke import api, nonce, wait_for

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
                type="locked", manifest={"template": "web-example", "protocol": "web"}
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
    api(player, BASE, path, "POST", {})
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
        evidence = curl + [grant["gateway"] + "/evidence"]
        assert subprocess.check_output(evidence) == b"200"
        assert command("withdraw", state["version"])["state"] == "withdrawn"
        assert player.get(BASE + "/api/v1" + path, timeout=20).status_code == 404
        assert subprocess.check_output(evidence) in (b"401", b"403", b"404")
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
