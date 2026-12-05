from datetime import datetime, timezone

from flask import abort, current_app, g, has_request_context, redirect, request, url_for

from CTFd.models import (
    Challenges,
    Hints,
    Solutions,
    SolutionUnlocks,
    Solves,
    Teams,
    Users,
    db,
)
from CTFd.plugins.kn1ghts.api import failure
from CTFd.plugins.kn1ghts.config import START_AT, attempt_denial, event_window
from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    Mission,
    MissionRevision,
    Stage,
    Wave,
)
from CTFd.plugins.kn1ghts.onboarding import TEAM_LIMIT, lock_row, rules_accepted
from CTFd.plugins.kn1ghts.progression import sequentially_eligible
from CTFd.utils import get_config
from CTFd.utils.config import is_teams_mode
from CTFd.utils.dates import ctf_paused, ctftime
from CTFd.utils.user import get_current_user, is_admin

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
        if user.type != "admin":
            if endpoint == "api.challenges_challenge_attempt":
                window = attempt_denial(lock=True, start=START_AT)
                if window:
                    return failure(*window)
            protect_stage_request(endpoint)
        return None
    if endpoint != "challenges.listing":
        return failure(*result)
    _, code, _ = result
    if code == "auth_required":
        return redirect(url_for("auth.login", next=url_for("challenges.listing")))
    if code == "rules_required":
        return redirect(url_for("kn1ghts.index", _anchor="rules"))
    return redirect(url_for("teams.private"))


def protect_download(file):
    if not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return
    user = get_current_user()
    if participant_denial(user):
        abort(404)
    if user.type == "admin":
        return
    if (
        current_app.config.get("UPLOAD_PROVIDER") == "s3"
        or get_config("challenge_visibility") == "admins"
        or (get_config("verify_emails") and not user.verified)
    ):
        abort(404)
    if file.type == "challenge":
        require_stage(file.challenge_id, user=user, lock=True)
        return
    solution = db.session.get(Solutions, file.solution_id)
    require_stage(solution.challenge_id if solution else None, user=user, lock=True)
    if (
        solution.state not in ("visible", "solved")
        or (
            solution.state == "solved"
            and not Solves.query.filter_by(
                team_id=user.team_id, challenge_id=solution.challenge_id
            ).first()
        )
        or not SolutionUnlocks.query.filter_by(
            account_id=user.account_id, target=solution.id
        ).first()
    ):
        abort(404)


def protect_response(response):
    if request.endpoint == "views.files" or getattr(
        g, "kn1ghts_private_response", False
    ):
        response.headers["Cache-Control"] = "no-store"
    return response


def mission_content_open(*, lock=False):
    phase, _, _ = event_window(start=START_AT, lock=lock)
    return (
        (
            phase == "open"
            or (
                phase == "upcoming"
                and current_app.config.get("KN1GHTS_LOCAL_PREVIEW") is True
            )
        )
        and ctftime()
        and not ctf_paused()
    )


def active_stages(team_id=None):
    return (
        db.session.query(ActiveStage)
        .join(Stage, Stage.id == ActiveStage.stage_id)
        .join(MissionRevision, MissionRevision.id == Stage.revision_id)
        .join(Mission, Mission.id == MissionRevision.mission_id)
        .join(Wave, Wave.id == Mission.wave_id)
        .join(Challenges, Challenges.id == ActiveStage.challenge_id)
        .filter(
            Wave.id == ActiveStage.wave_id,
            Wave.status == "published",
            Wave.published_at <= datetime.now(timezone.utc).replace(tzinfo=None),
            db.or_(Wave.due_at.is_(None), Wave.published_at >= Wave.due_at),
            db.or_(
                Mission.active_revision_no == MissionRevision.revision_no,
                db.and_(
                    Mission.active_revision_no.is_(None),
                    MissionRevision.published_at == Wave.published_at,
                ),
            ),
            sequentially_eligible(team_id),
            Stage.challenge_id == ActiveStage.challenge_id,
            Challenges.state == "visible",
        )
    )


def permitted_challenges():
    if not current_app.config.get("KN1GHTS_EVENT_ENABLED") or (
        has_request_context() and is_admin()
    ):
        return None
    if (
        not has_request_context()
        or participant_denial(get_current_user())
        or not mission_content_open()
    ):
        return set()
    user = get_current_user()
    return {
        challenge_id
        for challenge_id, requirements in active_stages(user.team_id).with_entities(
            ActiveStage.challenge_id, Challenges.requirements
        )
        if prerequisites_met(requirements, user)
    }


def prerequisites_met(requirements, user):
    prerequisites = (requirements or {}).get("prerequisites")
    if not prerequisites:
        return True
    if user is None or not user.team_id:
        return False
    solved = {
        challenge_id
        for (challenge_id,) in Solves.query.with_entities(Solves.challenge_id).filter(
            Solves.team_id == user.team_id, Solves.challenge_id.in_(prerequisites)
        )
    }
    return set(prerequisites) <= solved


def require_stage(challenge_id, *, lock=False, user=None, team_id=None):
    if not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return
    if not mission_content_open(lock=lock) or type(challenge_id) is not int:
        abort(404)
    if user is not None:
        team_id = user.team_id
    if not team_id:
        abort(404)
    row = active_stages(team_id).filter(ActiveStage.challenge_id == challenge_id)
    if lock:
        candidate = row.first()
        if candidate is None:
            abort(404)
        if db.engine.dialect.name == "sqlite":
            lock_row(db.session, Wave.__table__, candidate.wave_id)
        wave = (
            Wave.query.filter_by(id=candidate.wave_id)
            .with_for_update(read=True)
            .first()
        )
        if wave is None or wave.status != "published":
            abort(404)
        current = (
            ActiveStage.query.with_entities(ActiveStage.stage_id)
            .filter_by(challenge_id=challenge_id, wave_id=wave.id)
            .with_for_update(read=True)
            .first()
        )
        if current is None:
            abort(404)
        row = row.filter(ActiveStage.wave_id == wave.id)
    stage = row.with_entities(ActiveStage.challenge_id, Challenges.requirements).first()
    if stage is None or (
        user is not None and not prerequisites_met(stage.requirements, user)
    ):
        abort(404)


def optional_id(value):
    if type(value) is int:
        return value
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdecimal()
        and len(value) <= 10
    ):
        return int(value)
    return None


def scoped_resource(args, field, model):
    resource_id = optional_id(args.get(field))
    resource = db.session.get(model, resource_id) if resource_id is not None else None
    require_stage(
        resource.challenge_id if resource else None,
        lock=request.method == "POST",
        user=get_current_user(),
    )


def protect_stage_request(endpoint):
    args = request.view_args or {}
    if endpoint == "api.challenges_challenge_attempt":
        payload = request.get_json(silent=True) if request.is_json else request.form
        value = payload.get("challenge_id") if hasattr(payload, "get") else None
        require_stage(optional_id(value), lock=True, user=get_current_user())
    elif endpoint.startswith("api.challenges_") and "challenge_id" in args:
        require_stage(
            optional_id(args["challenge_id"]),
            lock=request.method not in ("GET", "HEAD", "OPTIONS"),
            user=get_current_user(),
        )
    elif "hint_id" in args and endpoint.startswith("api.hints_"):
        scoped_resource(args, "hint_id", Hints)
    elif "solution_id" in args and endpoint.startswith("api.solutions_"):
        scoped_resource(args, "solution_id", Solutions)
    elif endpoint == "api.unlocks_unlock_list" and request.method == "POST":
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or payload.get("type") not in (
            "hints",
            "solutions",
        ):
            abort(404)
        model = Hints if payload["type"] == "hints" else Solutions
        scoped_resource(payload, "target", model)
    elif endpoint.startswith(("api.users_", "api.teams_")):
        # These aggregate projections include historical challenge identifiers.
        abort(404)


def scope_solve_history(query):
    allowed = permitted_challenges()
    return query if allowed is None else query.filter(Solves.challenge_id.in_(allowed))
