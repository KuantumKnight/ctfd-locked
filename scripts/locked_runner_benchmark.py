"""Measure approved example instances on a dedicated Linux test runner. No automatic quota changes."""
import argparse
import json
import secrets
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import docker

from runner.engine import Engine


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", default="runner/catalog.json")
    parser.add_argument("--template", default="web-example")
    parser.add_argument("--instances", type=int, default=3)
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--output", default="locked-load-report.json")
    args = parser.parse_args()
    if not 1 <= args.instances <= 20 or not 5 <= args.seconds <= 120:
        parser.error("Use 1–20 instances and a 5–120 second measurement window")
    catalog = json.loads(Path(args.catalog).read_text())
    if args.template not in catalog:
        parser.error("Select an approved catalog template")
    client = docker.from_env()
    # Reserve a disjoint test ID range; refuse to touch any existing resources.
    ids = [920000 + index for index in range(args.instances)]
    for instance_id in ids:
        if client.containers.list(
            all=True, filters={"label": f"ctfd.instance={instance_id}"}
        ):
            raise RuntimeError("Benchmark resource IDs are in use")
    report = {
        "template": args.template,
        "instances": args.instances,
        "sample_seconds": args.seconds,
        "memory_peak_bytes": 0,
        "pids_peak": 0,
        "cpu_usage_ns": 0,
        "note": "Idle/startup measurement only. Run representative solve workloads before setting competition capacity.",
    }
    with tempfile.TemporaryDirectory() as directory:
        engine = Engine(
            client, str(Path(directory) / "runner.db"), catalog, capacity=args.instances
        )
        try:
            start = time.monotonic()
            for instance_id in ids:
                engine.provision(
                    instance_id,
                    {
                        "version": 1,
                        "generation": 1,
                        "template": args.template,
                        "flag": "CTF{" + secrets.token_hex(24) + "}",
                        "seed": secrets.token_hex(32),
                        "expires_at": (
                            datetime.now(timezone.utc) + timedelta(minutes=30)
                        ).isoformat(),
                        "cpu": 0.5,
                        "memory_mb": 256,
                        "pids": 64,
                    },
                )
            report["startup_seconds"] = time.monotonic() - start
            end = time.monotonic() + args.seconds
            while time.monotonic() < end:
                stats = [
                    client.containers.get(engine.get(i)["container"]).stats(
                        stream=False
                    )
                    for i in ids
                ]
                report["memory_peak_bytes"] = max(
                    report["memory_peak_bytes"],
                    sum(s.get("memory_stats", {}).get("usage", 0) for s in stats),
                )
                report["pids_peak"] = max(
                    report["pids_peak"],
                    sum(s.get("pids_stats", {}).get("current", 0) for s in stats),
                )
                report["cpu_usage_ns"] = max(
                    report["cpu_usage_ns"],
                    sum(
                        s.get("cpu_stats", {})
                        .get("cpu_usage", {})
                        .get("total_usage", 0)
                        for s in stats
                    ),
                )
                time.sleep(1)
        finally:
            for instance_id in ids:
                engine.stop(instance_id, 2)
    Path(args.output).write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"Measured {args.instances} approved instances; report saved to {args.output}"
    )


if __name__ == "__main__":
    main()
