import os
from datetime import datetime, timezone

START_AT = datetime(2026, 12, 27, 3, 30, tzinfo=timezone.utc)


def configure(app):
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
    return True
