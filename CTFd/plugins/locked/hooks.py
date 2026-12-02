import threading
import uuid

from flask import abort, current_app, g, has_app_context, has_request_context, request
from sqlalchemy import event as sql_event
from sqlalchemy import inspect
from sqlalchemy.orm import Session
from werkzeug.exceptions import Forbidden

from CTFd.models import Hints, Submissions, Users, db
from CTFd.utils import get_config
from CTFd.utils.dates import ctftime
from CTFd.utils.user import get_current_user, is_admin

from . import service

_sqlite_lock = threading.RLock()


def prepare_submission(user, team):
    if "locked" not in current_app.extensions or is_admin() or not team:
        return None
    if db.engine.dialect.name == "sqlite" and not getattr(
        g, "locked_sqlite_lock", False
    ):
        _sqlite_lock.acquire()
        g.locked_sqlite_lock = True
    team = service.lock_team(team.id)
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import rejected_from_scoring
        from CTFd.plugins.kn1ghts.policy import participant_denial

        db.session.refresh(
            user, attribute_names=["team_id", "banned"], with_for_update=True
        )
        denied = participant_denial(user, team, lock=True)
        if denied:
            raise Forbidden(denied[2])
        if rejected_from_scoring(team.id):
            raise Forbidden("A reviewed decision disqualifies this team from scoring.")
    row = service.restriction(team.id)
    if row.until:
        db.session.commit()
        return {
            "success": True,
            "data": {
                "status": "restricted",
                "message": "Your team's submissions are temporarily paused. Contact an organizer for review.",
                "until": row.until.isoformat() + "Z",
            },
        }, 423


def before_request():
    if (
        request.endpoint
        in {
            "locked.artifact",
            "locked.instance",
            "locked.instance_action",
            "locked.ticket",
        }
        and request.method == "POST"
        and request.headers.get("Authorization")
        and not request.is_json
    ):
        abort(401)
    g.locked_correlation = str(uuid.uuid4())
    g.locked_admin = is_admin()
    if g.locked_admin and request.method in ("POST", "PATCH", "DELETE"):
        g.locked_memberships = {u.id: u.team_id for u in Users.query.all()}


def after_request(response):
    if request.path.startswith(("/api/v1/locked", "/fair-play", "/admin/locked")):
        response.headers["Cache-Control"] = "no-store"
    if not is_admin() and response.status_code < 400:
        user = get_current_user()
        if user and user.team_id:
            challenge_id = (request.view_args or {}).get("challenge_id")
            if (
                request.method == "GET"
                and request.path.startswith("/api/v1/challenges/")
                and challenge_id
            ):
                service.event(
                    "challenge.accessed", user.team_id, int(challenge_id), user.id
                )
            if request.method == "POST" and request.path == "/api/v1/unlocks":
                payload = request.get_json(silent=True) or {}
                if payload.get("type") == "hints":
                    hint = Hints.query.get(payload.get("target"))
                    if hint:
                        service.event(
                            "hint.unlocked",
                            user.team_id,
                            hint.challenge_id,
                            user.id,
                            details={"hint_id": hint.id},
                        )
    if getattr(g, "locked_memberships", None):
        for user_id, previous in g.locked_memberships.items():
            user = Users.query.get(user_id)
            if user and user.team_id != previous:
                from .models import Grant

                Grant.query.filter_by(user_id=user_id).update({"revoked": True})
                service.event(
                    "membership.override",
                    user.team_id,
                    user_id=user_id,
                    details={
                        "previous_team_id": previous,
                        "admin_id": get_current_user().id,
                    },
                )
    if response.status_code < 400:
        db.session.commit()
    else:
        db.session.rollback()
    return response


def teardown(exception):
    if getattr(g, "locked_sqlite_lock", False):
        g.locked_sqlite_lock = False
        _sqlite_lock.release()


@sql_event.listens_for(Session, "before_flush")
def freeze_membership(session, context, instances):
    if has_app_context() and "locked" in current_app.extensions:
        # Redact issued flags even if pasted into a standard challenge's form.
        # Validation has already completed before a Submission is persisted.
        for obj in list(session.new) + list(session.dirty):
            if isinstance(obj, Submissions):
                obj.provided = "[redacted]"
    if (
        not has_request_context()
        or "locked" not in current_app.extensions
        or getattr(g, "locked_admin", False)
        or not get_config("start")
        or not ctftime()
    ):
        return
    for obj in session.dirty:
        if isinstance(obj, Users) and inspect(obj).attrs.team_id.history.has_changes():
            raise Forbidden(
                "Team membership is frozen during competition; contact an organizer"
            )
