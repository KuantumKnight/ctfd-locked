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
        if end_at.utcoffset() is None or end_at <= START_AT:
            raise ValueError(
                "KN1GHTS_END_AT must include an offset and follow the start"
            )
        end_at = end_at.astimezone(timezone.utc)
    app.config["KN1GHTS_EVENT_END"] = end_at
    app.config["KN1GHTS_EVENT_NAME"] = (
        "KN1GHTS Synthetic Preview"
        if app.config.get("KN1GHTS_LOCAL_PREVIEW") is True
        else "KN1GHTS"
    )
    return True
