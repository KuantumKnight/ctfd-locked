"""Real Linux Docker checks. Enabled explicitly in Linux CI or on a dedicated test runner."""
import base64
import json
import os
import socket
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import docker
import pytest

from runner.engine import Engine

pytestmark = pytest.mark.skipif(
    os.environ.get("LOCKED_DOCKER_TESTS") != "1",
    reason="Requires a running Linux Docker engine and example images",
)


def test_real_instances_are_isolated_and_examples_solve(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCKED_ALLOW_LOCAL_IMAGES", "1")
    client = docker.from_env()
    engine = Engine(
        client,
        str(tmp_path / "runner.db"),
        {
            "web": {"image": "ctfd-locked-web:dev", "port": 8080, "protocol": "web"},
            "tcp": {"image": "ctfd-locked-tcp:dev", "port": 9000, "protocol": "tcp"},
        },
    )
    ids = (910001, 910002, 910003)
    try:
        for instance_id, flag, template in zip(
            ids, ("CTF{alpha}", "CTF{beta}", "CTF{gamma}"), ("web", "web", "tcp")
        ):
            engine.provision(
                instance_id,
                {
                    "version": 1,
                    "generation": 1,
                    "template": template,
                    "flag": flag,
                    "seed": str(instance_id),
                    "cpu": 0.5,
                    "memory_mb": 256,
                    "pids": 64,
                    "expires_at": (
                        datetime.now(timezone.utc) + timedelta(minutes=30)
                    ).isoformat(),
                },
            )
        time.sleep(1)
        for instance_id, expected in zip(ids[:2], ("CTF{alpha}", "CTF{beta}")):
            address, port, protocol = engine.endpoint(instance_id, 1)
            assert protocol == "web"
            records = json.loads(
                urllib.request.urlopen(
                    f"http://{address}:{port}/evidence", timeout=5
                ).read()
            )
            decoded = [base64.b64decode(item["payload"]).decode() for item in records]
            assert decoded.count(expected) == 1
            container = client.containers.get(engine.get(instance_id)["container"])
            host = container.attrs["HostConfig"]
            assert not host["Privileged"] and host["ReadonlyRootfs"]
            assert container.attrs["Config"]["User"] == "1001:1001"
            assert host["Memory"] == 256 * 1024 * 1024
            network_name = next(iter(container.attrs["NetworkSettings"]["Networks"]))
            assert client.networks.get(network_name).attrs["Internal"]
            assert not host.get("Binds")
            assert not host.get("PortBindings")
        address, port, protocol = engine.endpoint(ids[2], 1)
        assert protocol == "tcp"
        with socket.create_connection((address, port), timeout=5) as stream:
            data = b""
            while chunk := stream.recv(65536):
                data += chunk
        records = json.loads(data.split(b"\n", 1)[1])
        assert "CTF{gamma}" in [
            base64.b64decode(item["payload"]).decode() for item in records
        ]
        # Connections between separate team networks must fail even if the peer address is known.
        first = client.containers.get(engine.get(ids[0])["container"])
        second = client.containers.get(engine.get(ids[1])["container"])
        peer_ip = next(iter(second.attrs["NetworkSettings"]["Networks"].values()))[
            "IPAddress"
        ]
        result = first.exec_run(
            [
                "python",
                "-c",
                "import socket,sys; s=socket.socket();s.settimeout(2);sys.exit(0 if s.connect_ex((sys.argv[1],8080)) else 1)",
                peer_ip,
            ]
        )
        assert result.exit_code == 0
    finally:
        for instance_id in ids:
            engine.stop(instance_id, 2)
