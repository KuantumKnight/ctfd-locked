import os
from datetime import datetime, timezone

START_AT = datetime(2026, 12, 27, 3, 30, tzinfo=timezone.utc)


def configure(app):
    if os.getenv("KN1GHTS_FIXTURE_MODE", "").lower() == "true":
        raise ValueError("Use the loopback preview launcher for KN1GHTS fixtures")

    if os.getenv("KN1GHTS_ENABLED", "").lower() != "true":
        return False

    end = os.getenv("KN1GHTS_END_AT")
    end_at = None
    if end:
        end_at = datetime.fromisoformat(end)
        if end_at.utcoffset() is None or end_at.microsecond or end_at <= START_AT:
            raise ValueError(
                "KN1GHTS_END_AT must specify whole seconds with an offset and follow the start"
            )
        end_at = end_at.astimezone(timezone.utc)
    app.config["KN1GHTS_EVENT_END"] = end_at
    app.config["KN1GHTS_EVENT_NAME"] = (
        "KN1GHTS Synthetic Preview"
        if app.config.get("KN1GHTS_LOCAL_PREVIEW") is True
        else "KN1GHTS"
    )
    return True


def now_utc():
    return datetime.now(timezone.utc)


def event_window(now=None, *, start=None, lock=False, exclusive=False):
    from flask import current_app

    from CTFd.models import db
    from CTFd.plugins.kn1ghts.models import EventClosure
    from CTFd.plugins.kn1ghts.onboarding import lock_row
    from CTFd.utils import get_config

    query = EventClosure.query.filter_by(id=1)
    if lock or exclusive:
        if db.engine.dialect.name == "sqlite":
            lock_row(db.session, EventClosure.__table__, 1)
        query = query.populate_existing().with_for_update(read=not exclusive)
    row = query.one()

    configured = current_app.config["KN1GHTS_EVENT_END"]
    native = get_config("end")
    limits = [configured] if configured else []
    if native:
        limits.append(datetime.fromtimestamp(int(native), timezone.utc))
    end = min(limits) if limits else None
    if row.closed_at is not None:
        end = row.cutoff.replace(tzinfo=timezone.utc)
    if now is None:
        now = now_utc()
    start = start or START_AT
    if row.closed_at is not None or (end is not None and now >= end):
        phase = "ended"
    elif now < start:
        phase = "upcoming"
    else:
        phase = "open"
    return phase, end, row


def attempt_denial(*, lock=False, start=None):
    from flask import current_app

    phase, _, _ = event_window(start=start, lock=lock)
    if phase == "ended":
        return 403, "event_closed", "The competition has ended."
    if phase == "upcoming" and not current_app.config.get("KN1GHTS_LOCAL_PREVIEW"):
        return 403, "event_upcoming", "The competition has not started."
    return None
