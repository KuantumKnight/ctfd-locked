from datetime import datetime, timezone

from flask import current_app, jsonify

from CTFd.plugins.kn1ghts.config import START_AT
from CTFd.utils.user import get_current_user


def iso_utc(timestamp):
    return timestamp.isoformat().replace("+00:00", "Z")


def bootstrap():
    now = datetime.now(timezone.utc)
    end = current_app.config["KN1GHTS_EVENT_END"]
    state = "upcoming"
    if now >= START_AT:
        state = "ended" if end is not None and now >= end else "open"

    data = {
        "event": {
            "name": current_app.config["KN1GHTS_EVENT_NAME"],
            "start_at": iso_utc(START_AT),
            "end_at": iso_utc(end) if end is not None else None,
            "server_now": iso_utc(now),
            "state": state,
        }
    }
    user = get_current_user()
    if user is not None:
        data["viewer"] = {
            "authenticated": True,
            "mode": "native",
            "intro_state": "not_started",
            "rules_required": True,
            "team_present": user.team_id is not None,
        }
    response = jsonify(success=True, data=data)
    response.cache_control.no_store = True
    return response
