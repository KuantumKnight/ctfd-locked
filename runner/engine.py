"""Approved-template provisioning with durable generation tombstones."""
import hashlib
import json
import os
import re
import secrets
import socket
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from docker.errors import ImageNotFound


class CapacityError(Exception):
    pass


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


class Engine:
    def __init__(self, docker_client, state_path, catalog, capacity=20):
        self.docker = docker_client
        self.catalog, self.capacity = catalog, capacity
        self.lock = threading.RLock()
        Path(state_path).parent.mkdir(parents=True, exist_ok=True)
        self.state = sqlite3.connect(state_path, check_same_thread=False)
        self.state.row_factory = sqlite3.Row
        self.state.execute(
            "CREATE TABLE IF NOT EXISTS instances (id INTEGER PRIMARY KEY, generation INTEGER NOT NULL, "
            "template TEXT, container TEXT, expires REAL, status TEXT NOT NULL)"
        )
        self.state.commit()

    def get(self, instance_id):
        return self.state.execute(
            "SELECT * FROM instances WHERE id=?", (instance_id,)
        ).fetchone()

    def save(self, instance_id, generation, template, container, expires, status):
        self.state.execute(
            "INSERT INTO instances VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "generation=excluded.generation,template=excluded.template,container=excluded.container,"
            "expires=excluded.expires,status=excluded.status",
            (instance_id, generation, template, container, expires, status),
        )
        self.state.commit()

    def remove_resources(self, instance_id):
        # Select by exact trusted labels, never participant-provided names or shell commands.
        for container in self.docker.containers.list(
            all=True,
            filters={"label": ["ctfd.locked=true", f"ctfd.instance={instance_id}"]},
        ):
            container.remove(force=True, v=True)
        for network in self.docker.networks.list(
            filters={"label": ["ctfd.locked=true", f"ctfd.instance={instance_id}"]}
        ):
            network.remove()

    def provision(self, instance_id, spec):
        with self.lock:
            template = self.catalog.get(spec["template"])
            if not template:
                raise ValueError("Template is not approved")
            image = template["image"]
            if (
                "@sha256:" not in image
                and os.environ.get("LOCKED_ALLOW_LOCAL_IMAGES") != "1"
            ):
                raise ValueError("Production images must be pinned by digest")
            expires = timestamp(spec["expires_at"])
            if (
                not datetime.now(timezone.utc).timestamp()
                < expires
                <= datetime.now(timezone.utc).timestamp() + 31 * 60
            ):
                raise ValueError("Invalid lease")
            previous = self.get(instance_id)
            generation = spec["generation"]
            if previous and generation < previous["generation"]:
                raise ValueError("Stale generation")
            if previous and generation == previous["generation"]:
                if previous["status"] == "stopped":
                    raise ValueError("Stopped generation cannot be resurrected")
                if previous["status"] == "running":
                    try:
                        container = self.docker.containers.get(previous["container"])
                        container.reload()
                        if container.status == "running":
                            return {"status": "running", "generation": generation}
                    except Exception:
                        pass
            running = self.state.execute(
                "SELECT COUNT(*) FROM instances WHERE status='running' AND id!=?",
                (instance_id,),
            ).fetchone()[0]
            if running >= self.capacity:
                raise CapacityError()
            try:
                approved_image = self.docker.images.get(image)
            except ImageNotFound:
                approved_image = self.docker.images.pull(image)
            # Image-declared anonymous volumes bypass the read-only root and
            # bounded tmpfs policy, so even approved templates may not use them.
            if approved_image.attrs.get("Config", {}).get("Volumes"):
                raise ValueError("Challenge images must not declare writable volumes")
            self.remove_resources(instance_id)
            self.save(
                instance_id, generation, spec["template"], None, expires, "starting"
            )
            labels = {
                "ctfd.locked": "true",
                "ctfd.instance": str(instance_id),
                "ctfd.generation": str(generation),
            }
            network = self.docker.networks.create(
                f"locked-{instance_id}",
                driver="bridge",
                internal=True,
                labels=labels,
                enable_ipv6=False,
            )
            try:
                port = int(template["port"])
                container = self.docker.containers.run(
                    image,
                    detach=True,
                    name=f"locked-{instance_id}",
                    network=network.name,
                    labels=labels,
                    user="1001:1001",
                    read_only=True,
                    cap_drop=["ALL"],
                    security_opt=["no-new-privileges:true"],
                    nano_cpus=int(spec["cpu"] * 1_000_000_000),
                    mem_limit=f"{spec['memory_mb']}m",
                    memswap_limit=f"{spec['memory_mb']}m",
                    pids_limit=spec["pids"],
                    tmpfs={
                        "/tmp": "rw,noexec,nosuid,size=16m,uid=1001,gid=1001,mode=1770"
                    },
                    environment={
                        "LOCKED_FLAG": spec["flag"],
                        "LOCKED_SEED": spec["seed"],
                        "LOCKED_PASSWORD": secrets.token_urlsafe(24),
                    },
                    restart_policy={"Name": "no"},
                    log_config={
                        "Type": "local",
                        "Config": {
                            "max-size": "1m",
                            "max-file": "1",
                            "compress": "false",
                        },
                    },
                )
                container.reload()
                address = (
                    container.attrs["NetworkSettings"]["Networks"]
                    .get(network.name, {})
                    .get("IPAddress")
                )
                if not address:
                    raise RuntimeError("Challenge network unavailable")
                deadline = time.monotonic() + 30
                while True:
                    try:
                        with socket.create_connection((address, port), timeout=1):
                            break
                    except OSError as exc:
                        if time.monotonic() >= deadline:
                            raise TimeoutError(
                                "Challenge service did not become ready"
                            ) from exc
                        time.sleep(0.25)
                self.save(
                    instance_id,
                    generation,
                    spec["template"],
                    container.id,
                    expires,
                    "running",
                )
            except Exception:
                self.remove_resources(instance_id)
                self.save(
                    instance_id, generation, spec["template"], None, expires, "failed"
                )
                raise
            return {"status": "running", "generation": generation}

    def stop(self, instance_id, generation):
        with self.lock:
            row = self.get(instance_id)
            if row and generation < row["generation"]:
                return {"status": row["status"], "generation": row["generation"]}
            self.remove_resources(instance_id)
            self.save(
                instance_id,
                generation,
                row["template"] if row else None,
                None,
                0,
                "stopped",
            )
            return {"status": "stopped", "generation": generation}

    def extend(self, instance_id, generation, expires_at):
        with self.lock:
            row = self.get(instance_id)
            expires = timestamp(expires_at)
            if (
                not row
                or row["generation"] != generation
                or row["status"] != "running"
                or not datetime.now(timezone.utc).timestamp()
                < expires
                <= datetime.now(timezone.utc).timestamp() + 31 * 60
            ):
                raise ValueError("Invalid extension")
            self.state.execute(
                "UPDATE instances SET expires=MAX(expires, ?) WHERE id=?",
                (expires, instance_id),
            )
            self.state.commit()
            return {"status": "running"}

    def endpoint(self, instance_id, generation):
        with self.lock:
            row = self.get(instance_id)
            if (
                not row
                or row["generation"] != generation
                or row["status"] != "running"
                or row["expires"] <= datetime.now(timezone.utc).timestamp()
            ):
                raise ValueError("Instance unavailable")
            container = self.docker.containers.get(row["container"])
            container.reload()
            if container.status != "running":
                raise ValueError("Instance stopped")
            template = self.catalog[row["template"]]
            network_name = f"locked-{instance_id}"
            network = container.attrs["NetworkSettings"]["Networks"].get(network_name)
            if not network or not network.get("IPAddress"):
                raise ValueError("Instance network unavailable")
            return (
                network["IPAddress"],
                int(template["port"]),
                template["protocol"],
            )

    def reconcile(self):
        with self.lock:
            now = datetime.now(timezone.utc).timestamp()
            for row in self.state.execute(
                "SELECT * FROM instances WHERE status IN ('running','starting')"
            ).fetchall():
                if row["expires"] <= now:
                    self.stop(row["id"], row["generation"])
                elif row["status"] == "running":
                    try:
                        container = self.docker.containers.get(row["container"])
                        container.reload()
                        if container.status != "running":
                            self.stop(row["id"], row["generation"])
                    except Exception:
                        self.stop(row["id"], row["generation"])
                else:
                    # Remove an interrupted creation without blocking a retry of the same command.
                    self.remove_resources(row["id"])
                    self.save(
                        row["id"],
                        row["generation"],
                        row["template"],
                        None,
                        row["expires"],
                        "failed",
                    )
            rows = self.state.execute(
                "SELECT id,generation FROM instances WHERE status='running'"
            ).fetchall()
            return {"capacity": self.capacity, "instances": [dict(row) for row in rows]}

    def milestones(self):
        """Extract only the SDK's bounded, structured identifiers, not raw challenge logs."""
        with self.lock:
            result = []
            for row in self.state.execute(
                "SELECT * FROM instances WHERE status='running'"
            ).fetchall():
                container = self.docker.containers.get(row["container"])
                lines = container.logs(tail=100).decode(errors="replace").splitlines()
                for line in lines:
                    if not line.startswith("LOCKED_EVENT ") or len(line) > 256:
                        continue
                    try:
                        data = json.loads(line[len("LOCKED_EVENT ") :])
                        if not re.fullmatch(
                            r"[A-Za-z0-9_.:-]{1,64}", data.get("name", "")
                        ):
                            continue
                        identity = f"{row['id']}:{row['generation']}:{data['id']}"
                        result.append(
                            {
                                "kind": "milestone",
                                "instance_id": row["id"],
                                "generation": row["generation"],
                                "name": data["name"],
                                "event_id": hashlib.sha256(
                                    identity.encode()
                                ).hexdigest(),
                            }
                        )
                    except (ValueError, KeyError, TypeError):
                        continue
            return result
