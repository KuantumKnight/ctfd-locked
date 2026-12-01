from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from runner.app import app, instance_host
from runner.engine import CapacityError, Engine


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCKED_ALLOW_LOCAL_IMAGES", "1")
    client = Mock()
    client.images.get.return_value = SimpleNamespace(attrs={"Config": {}})
    client.containers.list.return_value = []
    client.networks.list.return_value = []
    client.networks.create.return_value = SimpleNamespace(name="locked-1")
    monkeypatch.setattr("runner.engine.socket.create_connection", MagicMock())
    container = Mock()
    container.id, container.status = "container-1", "running"
    container.attrs = {
        "NetworkSettings": {"Networks": {"locked-1": {"IPAddress": "172.30.10.2"}}}
    }
    client.containers.run.return_value = container
    client.containers.get.return_value = container
    return Engine(
        client,
        str(tmp_path / "state.db"),
        {"sample": {"image": "sample:dev", "port": 8080, "protocol": "web"}},
        capacity=1,
    )


def spec(generation=1):
    return {
        "version": 1,
        "generation": generation,
        "template": "sample",
        "flag": "CTF{team}",
        "seed": "a" * 64,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
        "cpu": 0.5,
        "memory_mb": 256,
        "pids": 64,
    }


def test_provisioning_is_idempotent_and_hardened(engine):
    assert engine.provision(1, spec())["status"] == "running"
    assert engine.provision(1, spec())["status"] == "running"
    assert engine.docker.containers.run.call_count == 1
    config = engine.docker.containers.run.call_args.kwargs
    assert config["user"] == "1001:1001" and config["read_only"]
    assert config["cap_drop"] == ["ALL"]
    assert config["security_opt"] == ["no-new-privileges:true"]
    assert config["network"] == "locked-1"
    assert "ports" not in config
    assert config["nano_cpus"] == 500_000_000
    assert config["mem_limit"] == "256m" and config["pids_limit"] == 64
    assert not {
        "LOCKED_ENCRYPTION_KEY",
        "LOCKED_DIGEST_KEY",
        "LOCKED_SERVICE_TOKEN",
    } & set(config["environment"])
    assert engine.docker.networks.create.call_args.kwargs["internal"]
    assert engine.endpoint(1, 1) == ("172.30.10.2", 8080, "web")


def test_provision_waits_for_challenge_port(engine, monkeypatch):
    connect = Mock(side_effect=[ConnectionRefusedError, MagicMock()])
    monkeypatch.setattr("runner.engine.socket.create_connection", connect)
    monkeypatch.setattr("runner.engine.time.sleep", Mock())

    assert engine.provision(1, spec())["status"] == "running"
    assert connect.call_count == 2


def test_image_volumes_cannot_bypass_storage_limits(engine):
    engine.docker.images.get.return_value.attrs = {"Config": {"Volumes": {"/data": {}}}}
    with pytest.raises(ValueError):
        engine.provision(1, spec())
    engine.docker.containers.run.assert_not_called()


def test_stop_tombstone_prevents_stale_restart(engine):
    engine.provision(1, spec())
    engine.stop(1, 2)
    with pytest.raises(ValueError):
        engine.provision(1, spec(1))
    with pytest.raises(ValueError):
        engine.provision(1, spec(2))
    assert engine.provision(1, spec(3))["status"] == "running"
    assert engine.stop(1, 2)["generation"] == 3


def test_capacity_queue_and_failed_create_cleanup(engine):
    engine.provision(1, spec())
    with pytest.raises(CapacityError):
        engine.provision(2, spec())
    engine.stop(1, 2)
    engine.docker.containers.run.side_effect = RuntimeError("Secret details")
    with pytest.raises(RuntimeError):
        engine.provision(2, spec())
    assert engine.get(2)["status"] == "failed"


def test_expired_lease_is_reaped_and_extension_cannot_resurrect(engine):
    engine.provision(1, spec())
    engine.state.execute("UPDATE instances SET expires=0")
    engine.state.commit()
    assert engine.reconcile()["instances"] == []
    with pytest.raises(ValueError):
        engine.extend(1, 1, spec()["expires_at"])
    with pytest.raises(ValueError):
        engine.endpoint(1, 1)


def test_unknown_templates_and_unpinned_production_images_fail(engine, monkeypatch):
    with pytest.raises(ValueError):
        engine.provision(1, dict(spec(), template="unapproved"))
    monkeypatch.delenv("LOCKED_ALLOW_LOCAL_IMAGES")
    with pytest.raises(ValueError):
        engine.provision(1, spec())


def test_durable_state_and_generation_recovery(engine, tmp_path):
    engine.provision(1, spec())
    recovered = Engine(engine.docker, str(tmp_path / "state.db"), engine.catalog)
    assert recovered.get(1)["generation"] == 1
    assert recovered.reconcile()["instances"] == [{"id": 1, "generation": 1}]
    recovered.stop(1, 2)
    assert engine.get(1)["status"] == "stopped"


def test_management_auth_and_validation(engine, monkeypatch):
    monkeypatch.setenv("LOCKED_SERVICE_TOKEN", "s" * 40)
    app.state.engine = engine
    client = TestClient(app)
    assert client.put("/manage/v1/instances/1", json=spec()).status_code == 401
    headers = {"Authorization": "Bearer " + "s" * 40}
    assert (
        client.put(
            "/manage/v1/instances/1", json=dict(spec(), cpu=99), headers=headers
        ).status_code
        == 422
    )
    assert (
        client.put("/manage/v1/instances/1", json=spec(), headers=headers).status_code
        == 200
    )
    assert client.get("/manage/v1/health", headers=headers).json()["capacity"] == 1


def test_host_scope_and_absent_gateway_credentials(monkeypatch):
    monkeypatch.setenv("LOCKED_GATEWAY_DOMAIN", "challenges.example.org")
    assert instance_host("i123.challenges.example.org") == 123
    client = TestClient(app)
    assert (
        client.get("/", headers={"Host": "i1.challenges.example.org"}).status_code
        == 401
    )
    assert client.get("/", headers={"Host": "i1.attacker.example"}).status_code == 404


def test_gateway_ticket_exchange_keeps_token_out_of_location(monkeypatch):
    monkeypatch.setenv("LOCKED_GATEWAY_DOMAIN", "challenges.example.org")

    async def authorize(token, instance_id, exchange=False):
        assert token == "ticket-value" and instance_id == 1 and exchange
        return {"protocol": "web", "token": "session-secret"}

    monkeypatch.setattr("runner.app.platform_authorize", authorize)
    client = TestClient(app)
    response = client.post(
        "/_locked/open",
        content="ticket=ticket-value",
        headers={"Host": "i1.challenges.example.org"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert (
        "Secure" in response.headers["set-cookie"]
        and "HttpOnly" in response.headers["set-cookie"]
    )
    assert "Domain=" not in response.headers["set-cookie"]
    assert "session-secret" not in response.headers["location"]


def test_interrupted_start_retries_without_resurrecting_stopped_generations(engine):
    engine.save(
        1, 1, "sample", None, datetime.now(timezone.utc).timestamp() + 60, "starting"
    )
    assert engine.reconcile()["instances"] == []
    assert engine.provision(1, spec())["status"] == "running"
    engine.stop(1, 1)
    assert engine.reconcile()["instances"] == []
    with pytest.raises(ValueError):
        engine.provision(1, spec())


def test_gateway_denials_are_private():
    client = TestClient(app)
    response = client.get("/evidence", headers={"Host": "i1.challenges.localhost"})
    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"
