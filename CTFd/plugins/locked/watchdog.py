"""Independent notifier for worker/runner outages; does not provision challenges."""
import time
from datetime import datetime, timedelta

from CTFd.models import db

from . import service
from .models import State, utcnow
from .worker import process_one


def inspect_health():
    for key, label in (
        ("worker_heartbeat", "Background worker"),
        ("runner_heartbeat", "Challenge runner"),
    ):
        row = State.query.get(key)
        stale = not row
        if row:
            try:
                at = datetime.fromisoformat(row.value["at"].rstrip("Z"))
                stale = at < utcnow() - timedelta(seconds=120)
            except (ValueError, KeyError):
                stale = True
        if stale:
            service.incident(
                "health_stale",
                0,
                None,
                f"{label} heartbeat is missing or older than two minutes.",
                "Check the service process, database, and private management connectivity.",
                [],
                "high",
                "direct_observation",
                key=f"health:{key}:" + utcnow().strftime("%Y%m%d%H"),
            )
    db.session.commit()


def run():
    started = time.monotonic()
    while True:
        if time.monotonic() - started > 120:
            inspect_health()
        # A separate process can deliver notifications even when the main worker is unavailable.
        for _ in range(20):
            if not process_one(kinds=("webhook", "event_webhook")):
                break
        db.session.remove()
        time.sleep(5)
