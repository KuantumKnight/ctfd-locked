import base64
import io
import json
import socket
import zipfile
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet

from CTFd.models import db
from CTFd.plugins.locked import service
from CTFd.plugins.locked.models import Assignment, Incident, Job
from CTFd.plugins.locked.worker import process_one
from locked_core.sdk import ArtifactOutput, AssignmentInput, forensic
from locked_core.security import Vault, public_destination

from .conftest import attempt, issued_flag


def test_generator_is_stable_distinct_and_solvable():
    first = AssignmentInput(1, 1, 1, 1, "a" * 64, "CTF{alpha}")
    second = AssignmentInput(2, 2, 1, 1, "b" * 64, "CTF{beta}")
    a, b = forensic(first), forensic(second)
    assert forensic(first).content == a.content and a.content != b.content
    for output, expected in ((a, first.flag), (b, second.flag)):
        with zipfile.ZipFile(io.BytesIO(output.content)) as archive:
            records = json.loads(archive.read("events.json"))
            decoded = [
                base64.b64decode(record["payload"]).decode() for record in records
            ]
            assert len(records) == 100 and decoded.count(expected) == 1


def test_provisioning_material_is_encrypted_at_rest(competition):
    flag = issued_flag(competition, "alpha")
    with competition["app"].app_context():
        row = Assignment.query.one()
        seed = service.vault().decrypt(row.seed_cipher)
        assert len(seed) == 64
        stored = db.session.execute(
            db.text("SELECT flag_cipher, seed_cipher FROM locked_assignments")
        ).one()
        assert flag not in str(stored) and seed not in str(stored)
        assert service.vault().decrypt(row.flag_cipher) == flag


@pytest.mark.parametrize("name", ["../flag", "/flag", "a/b", "a\\b", ".."])
def test_sdk_rejects_unsafe_artifact_names(name):
    with pytest.raises(ValueError):
        ArtifactOutput(name, b"x").validate()


def test_vault_flags_are_unpredictable_and_encrypted():
    vault = Vault(Fernet.generate_key().decode(), "k" * 32)
    flags = {vault.new_flag() for _ in range(100)}
    assert len(flags) == 100
    flag = flags.pop()
    encrypted = vault.encrypt(flag)
    assert flag not in encrypted and vault.decrypt(encrypted) == flag
    assert vault.digest(flag) == vault.digest(flag)
    with pytest.raises(ValueError):
        Vault(Fernet.generate_key().decode(), "weak")


@pytest.mark.parametrize(
    "url",
    [
        "http://hooks.example/path",
        "https://user:pass@hooks.example/path",
        "https://hooks.example:444/path",
        "https://other.example/path",
    ],
)
def test_webhook_rejects_unapproved_destinations(url):
    with pytest.raises(ValueError):
        public_destination(url, ["hooks.example"])


@pytest.mark.parametrize(
    "ip", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "192.0.2.1"]
)
def test_webhook_rejects_private_dns(ip):
    with patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))],
    ):
        with pytest.raises(ValueError):
            public_destination("https://hooks.example/path", ["hooks.example"])


def test_webhook_is_deduplicated_and_disabled_deliveries_are_recorded(competition):
    d = competition
    flag = issued_flag(d, "alpha")
    attempt(d, "beta", flag)
    attempt(d, "beta", flag)
    with d["app"].app_context():
        assert Incident.query.filter_by(category="foreign_flag").count() == 1
        assert Job.query.filter_by(kind="webhook").count() == 1
        assert process_one()
        assert Job.query.filter_by(kind="webhook").one().status == "skipped"


def test_webhook_pins_dns_and_does_not_follow_redirects(competition, monkeypatch):
    d = competition
    monkeypatch.setenv("LOCKED_WEBHOOK_HOSTS", "hooks.example")
    with patch(
        "socket.getaddrinfo",
        return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    ):
        assert (
            d["admin"]
            .patch(
                "/api/v1/locked/admin/settings",
                json={"webhook_url": "https://hooks.example/secret"},
            )
            .status_code
            == 200
        )
    d["admin"].post("/api/v1/locked/admin/webhook/test", json={})
    with d["app"].app_context():
        with patch(
            "CTFd.plugins.locked.worker.public_destination",
            return_value=(
                __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(
                    "https://hooks.example/secret"
                ),
                "8.8.8.8",
            ),
        ), patch("urllib3.HTTPSConnectionPool") as pool:
            pool.return_value.request.return_value.status = 302
            assert process_one()
            assert pool.call_args.args[0] == "8.8.8.8"
            assert pool.call_args.kwargs["assert_hostname"] == "hooks.example"
            assert pool.return_value.request.call_args.kwargs["redirect"] is False
            assert Job.query.filter_by(kind="event_webhook").one().status == "pending"
    settings = d["admin"].get("/api/v1/locked/admin/settings").json["data"]
    assert "secret" not in json.dumps(settings)
