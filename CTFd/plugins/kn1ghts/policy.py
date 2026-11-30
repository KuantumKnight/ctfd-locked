from flask import abort, current_app, g, redirect, request, url_for

from CTFd.models import Teams, Users, db
from CTFd.plugins.kn1ghts.api import failure
from CTFd.plugins.kn1ghts.onboarding import TEAM_LIMIT, rules_accepted
from CTFd.utils.config import is_teams_mode
from CTFd.utils.user import get_current_user

PROTECTED_PREFIXES = (
    "api.challenges_",
    "api.hints_",
    "api.solutions_",
    "api.unlocks_",
    "api.files_",
)
PROTECTED_ENDPOINTS = {
    "challenges.listing",
    "api.scoreboard_scoreboard_detail",
    "api.teams_team_private_solves",
    "api.teams_team_private_fails",
    "api.teams_team_public_solves",
    "api.teams_team_public_fails",
    "api.users_user_private_submissions",
    "api.users_user_private_solves",
    "api.users_user_private_fails",
    "api.users_user_public_solves",
    "api.users_user_public_fails",
    "locked.artifact",
    "locked.download",
    "locked.instance",
    "locked.instance_action",
    "locked.ticket",
}


def participant_denial(user, team=None, lock=False):
    if not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return None
    if user is None:
        return 401, "auth_required", "Sign in to continue."
    if user.banned:
        return 403, "team_required", "An active team is required."
    if user.type == "admin":
        return None
    if not rules_accepted(user.id, lock=lock):
        return 403, "rules_required", "Accept the current event rules to continue."

    if team is None and user.team_id is not None:
        team = db.session.get(Teams, user.team_id)
    if not is_teams_mode() or team is None or user.team_id != team.id or team.banned:
        return 403, "team_required", "An active team is required."
    members = Users.query.with_entities(Users.id).filter_by(
        team_id=team.id, banned=False
    )
    if lock:
        members = members.with_for_update(read=True)
    if len(members.limit(TEAM_LIMIT + 1).all()) > TEAM_LIMIT:
        return (
            403,
            "team_required",
            "An active team of up to three members is required.",
        )
    return None


def protect_participant_routes():
    endpoint = request.endpoint or ""
    if endpoint not in PROTECTED_ENDPOINTS and not endpoint.startswith(
        PROTECTED_PREFIXES
    ):
        return None
    g.kn1ghts_private_response = True
    user = get_current_user()
    if (
        endpoint == "api.challenges_challenge_attempt"
        and user is not None
        and user.type == "admin"
        and not request.args.get("preview")
    ):
        return failure(403, "staff_preview_required", "Use challenge preview as staff.")
    result = participant_denial(user)
    if result is None:
        return None
    if endpoint != "challenges.listing":
        return failure(*result)
    _, code, _ = result
    if code == "auth_required":
        return redirect(url_for("auth.login", next=url_for("challenges.listing")))
    if code == "rules_required":
        return redirect(url_for("kn1ghts.index", _anchor="rules"))
    return redirect(url_for("teams.private"))


def protect_download():
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        g.kn1ghts_private_response = True
        if participant_denial(get_current_user()):
            abort(404)


def protect_response(response):
    if getattr(g, "kn1ghts_private_response", False):
        response.headers["Cache-Control"] = "no-store"
    return response
