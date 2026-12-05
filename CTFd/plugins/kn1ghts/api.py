import re
from io import BytesIO
from uuid import uuid4

from flask import Blueprint, current_app, g, jsonify, request, send_file, session
from werkzeug.exceptions import HTTPException

from CTFd.models import Teams, Users, db
from CTFd.plugins.kn1ghts.config import START_AT, attempt_denial, event_window
from CTFd.plugins.kn1ghts.models import RulesAck
from CTFd.plugins.kn1ghts.onboarding import (
    active_rules,
    lock_row,
    rules_accepted,
    user_state,
)
from CTFd.utils.user import get_current_user

api = Blueprint("kn1ghts_api", __name__, url_prefix="/api/v1/kn1ghts")
LAST_CHECKPOINT = 5


def failure(status, code, message):
    response = jsonify(
        success=False,
        error={"code": code, "message": message, "request_id": uuid4().hex},
    )
    response.cache_control.no_store = True
    return response, status


@api.after_request
def no_store(response):
    response.cache_control.no_store = True
    return response


@api.before_request
def onboarded_session():
    if request.endpoint in (
        "kn1ghts_api.bootstrap",
        "kn1ghts_api.standings",
        "kn1ghts_api.wanted",
    ):
        return
    user = get_current_user()
    if user is None:
        return failure(401, "auth_required", "Sign in to continue.")
    if request.method in ("POST", "PATCH"):
        nonce = session.get("nonce")
        if not request.is_json:
            return failure(422, "invalid_input", "Send a JSON object.")
        if not nonce or nonce != request.headers.get("CSRF-Token"):
            return failure(403, "csrf_required", "Reload the page and retry.")
        if (request.endpoint or "").startswith("kn1ghts_api.authoring.") and (
            request.content_length is None or request.content_length > 5 * 1024 * 1024
        ):
            return failure(413, "request_too_large", "Use a request of at most 5 MiB.")
        if not isinstance(request.get_json(silent=True), dict):
            return failure(422, "invalid_input", "Send a JSON object.")
    g.kn1ghts_user_id = user.id


@api.errorhandler(HTTPException)
def session_error(error):
    if error.code == 401 or (
        error.response is not None and error.response.status_code == 302
    ):
        return failure(401, "auth_required", "Sign in to continue.")
    if error.code == 404:
        return failure(404, "not_found", "Resource not found.")
    if error.code == 403:
        return failure(403, "forbidden", "This request is forbidden.")
    return error


def iso_utc(timestamp):
    return timestamp.isoformat().replace("+00:00", "Z")


@api.get("/bootstrap")
def bootstrap():
    from CTFd.plugins.kn1ghts.config import now_utc

    now = now_utc()
    state, end, closure = event_window(now, start=START_AT)

    data = {
        "event": {
            "name": current_app.config["KN1GHTS_EVENT_NAME"],
            "start_at": iso_utc(START_AT),
            "end_at": iso_utc(end) if end is not None else None,
            "server_now": iso_utc(now),
            "state": state,
            "close_status": "finalized"
            if closure.closed_at
            else "pending"
            if state == "ended"
            else "not_due",
        }
    }
    user = get_current_user()
    if user is not None:
        state = user_state(user.id)
        data["viewer"] = {
            "authenticated": True,
            "mode": state.mode if state is not None else "immersive",
            "intro_state": state.intro_state if state is not None else "not_started",
            "checkpoint": state.checkpoint if state is not None else 0,
            "rules_required": not rules_accepted(user.id),
            "team_present": user.team_id is not None,
        }
    return jsonify(success=True, data=data)


@api.get("/rules")
def rules():
    revision = active_rules()
    if revision is None:
        return failure(503, "rules_unavailable", "Event rules have not been published.")
    return jsonify(
        success=True, data={"revision_id": revision.id, "body": revision.body}
    )


@api.post("/rules/accept")
def accept_rules():
    revision_id = request.json.get("revision_id")
    if type(revision_id) is not int or revision_id < 1:
        return failure(422, "invalid_input", "Supply a valid revision_id.")
    user_id = g.kn1ghts_user_id
    lock_row(db.session, Users.__table__, user_id)
    revision = active_rules(lock=True)
    if revision is None or revision.id != revision_id:
        return failure(
            409, "stale_revision", "Reload the current rules before accepting."
        )
    existing = (
        RulesAck.query.filter_by(user_id=user_id, rules_revision_id=revision_id)
        .with_for_update()
        .first()
    )
    if existing is None:
        db.session.add(RulesAck(user_id=user_id, rules_revision_id=revision_id))
    db.session.commit()
    return jsonify(success=True, data={"accepted": True})


@api.patch("/preferences")
def preferences():
    mode = request.json.get("mode")
    if mode not in ("native", "immersive"):
        return failure(422, "invalid_input", "Choose native or immersive.")
    row = user_state(g.kn1ghts_user_id, lock=True)
    row.mode = mode
    db.session.commit()
    return jsonify(success=True, data={"mode": mode})


@api.post("/intro")
def intro():
    action = request.json.get("action")
    checkpoint = request.json.get("checkpoint")
    if action not in ("advance", "skip", "complete") or (
        action == "advance"
        and (type(checkpoint) is not int or not 0 <= checkpoint <= LAST_CHECKPOINT)
    ):
        return failure(
            422, "invalid_input", "Supply a valid intro action and checkpoint."
        )

    row = user_state(g.kn1ghts_user_id, lock=True)
    if row.intro_state not in ("completed", "skipped"):
        if action == "skip":
            row.intro_state = "skipped"
        elif action == "complete" and row.checkpoint == LAST_CHECKPOINT:
            row.intro_state = "completed"
        elif action == "advance" and checkpoint == (
            0 if row.intro_state == "not_started" else row.checkpoint + 1
        ):
            row.checkpoint = checkpoint
            row.intro_state = "in_progress"
        elif action == "complete" or checkpoint > row.checkpoint:
            return failure(409, "stale_checkpoint", "Reload your intro checkpoint.")

    db.session.commit()
    return jsonify(
        success=True,
        data={"intro_state": row.intro_state, "checkpoint": row.checkpoint},
    )


@api.post("/staff/missions")
@api.patch("/staff/missions/<int:mission_id>")
def staff_mission(mission_id=None):
    from sqlalchemy.exc import IntegrityError

    from CTFd.plugins.kn1ghts.missions import MissionConflict, save_draft

    user = get_current_user()
    if user.type != "admin" or user.banned:
        return failure(403, "forbidden", "Staff access is required.")
    try:
        mission, revision, wave = save_draft(
            request.json, g.kn1ghts_user_id, mission_id
        )
        db.session.commit()
    except LookupError:
        db.session.rollback()
        return failure(404, "not_found", "Mission or wave not found.")
    except (MissionConflict, IntegrityError):
        db.session.rollback()
        return failure(409, "version_conflict", "Refresh the draft or wave and retry.")
    except ValueError as error:
        db.session.rollback()
        return failure(422, "invalid_input", str(error))
    return (
        jsonify(
            success=True,
            data={
                "id": mission.id,
                "revision": revision.revision_no,
                "wave_id": wave.id,
                "version": wave.version,
            },
        ),
        201 if mission_id is None else 200,
    )


@api.get("/staff/waves")
@api.get("/staff/waves/<int:wave_id>")
def staff_waves(wave_id=None):
    from CTFd.plugins.kn1ghts.models import Wave
    from CTFd.plugins.kn1ghts.waves import serialize_wave

    user = get_current_user()
    if user.type != "admin" or user.banned:
        return failure(403, "forbidden", "Staff access is required.")
    if wave_id is None:
        return jsonify(
            success=True,
            data={
                "items": [serialize_wave(wave) for wave in Wave.query.order_by(Wave.id)]
            },
        )
    wave = db.session.get(Wave, wave_id)
    if wave is None:
        return failure(404, "not_found", "Wave not found.")
    return jsonify(success=True, data=serialize_wave(wave))


@api.post("/staff/waves/<int:wave_id>/command")
def staff_wave_command(wave_id):
    from sqlalchemy.exc import IntegrityError, OperationalError

    from CTFd.plugins.kn1ghts.missions import MissionConflict
    from CTFd.plugins.kn1ghts.waves import apply_command, validate_command

    user = get_current_user()
    if user.type != "admin" or user.banned:
        return failure(403, "forbidden", "Staff access is required.")
    try:
        outcome = apply_command(
            wave_id, g.kn1ghts_user_id, *validate_command(request.json)
        )
        db.session.commit()
    except LookupError:
        db.session.rollback()
        return failure(404, "not_found", "Wave not found.")
    except (MissionConflict, IntegrityError, OperationalError):
        db.session.rollback()
        return failure(409, "version_conflict", "Refresh the wave and retry.")
    except (ValueError, OverflowError):
        db.session.rollback()
        return failure(
            422, "invalid_input", "Invalid wave command or scheduling timestamp."
        )
    return jsonify(success=True, data=outcome)


@api.get("/missions")
@api.get("/missions/<slug>")
def player_missions(slug=None):
    from CTFd.plugins.kn1ghts.models import Mission
    from CTFd.plugins.kn1ghts.policy import participant_denial
    from CTFd.plugins.kn1ghts.progression import progress_revision
    from CTFd.plugins.kn1ghts.projections import (
        dossier_content,
        mission_projection,
        mission_rows,
        stages_by_mission,
    )

    user = get_current_user()
    denied = participant_denial(user)
    if denied:
        if slug is None:
            return failure(*denied)
        return failure(404, "not_found", "Mission not found.")
    first = stages_by_mission()
    query = mission_rows()
    if slug is not None:
        row = query.filter(Mission.slug == slug).first()
        if row is not None:
            mission, revision, wave = row
            projection = mission_projection(mission, revision, wave, first)
            if projection is not None:
                if (
                    projection["state"] == "released"
                    and first[mission.id][0] == revision.id
                ):
                    projection.update(
                        revision=revision.revision_no,
                        progress_revision=progress_revision(user.team_id),
                        stages=first[mission.id][1],
                        **dossier_content(
                            revision,
                            first[mission.id][1],
                            include_assets=user.type != "admin",
                        ),
                    )
                elif projection["state"] == "released":
                    return failure(404, "not_found", "Mission not found.")
                return jsonify(success=True, data=projection)
        return failure(404, "not_found", "Mission not found.")

    cursor = request.args.get("cursor")
    if cursor is not None:
        if len(cursor) > 80:
            return failure(422, "invalid_input", "Invalid mission cursor.")
        query = query.filter(Mission.slug > cursor)
    items = []
    for mission, revision, wave in query.order_by(Mission.slug):
        projection = mission_projection(mission, revision, wave, first)
        if projection is not None:
            items.append(projection)
        if len(items) == 51:
            break
    return jsonify(
        success=True,
        data={
            "items": items[:50],
            "next_cursor": items[49]["slug"] if len(items) > 50 else None,
        },
    )


@api.get("/assets/<asset_id>")
def dossier_asset(asset_id):
    from CTFd.plugins.kn1ghts.author_manifest import digest
    from CTFd.plugins.kn1ghts.missions import DOSSIER_MEDIA_TYPES
    from CTFd.plugins.kn1ghts.models import DossierAsset, Mission, MissionRevision
    from CTFd.plugins.kn1ghts.policy import participant_denial, require_stage
    from CTFd.plugins.kn1ghts.projections import (
        mission_rows,
        stages_by_mission,
        visible_sections,
    )

    user = get_current_user()
    unavailable = (404, "not_found", "Asset not found.")
    if (
        user.type == "admin"
        or participant_denial(user)
        or not re.fullmatch(r"[0-9a-f]{32}", asset_id)
    ):
        return failure(*unavailable)
    asset = db.session.get(DossierAsset, asset_id)
    if asset is None or asset.media_type not in DOSSIER_MEDIA_TYPES.get(asset.kind, ()):
        return failure(*unavailable)
    row = mission_rows().filter(MissionRevision.id == asset.revision_id).first()
    if row is None:
        return failure(*unavailable)
    mission, revision, _ = row
    active = stages_by_mission(mission_id=mission.id).get(mission.id)
    if active is None or active[0] != revision.id:
        return failure(*unavailable)
    require_stage(active[1][0]["challenge_ref"], lock=True, user=user)
    selected = (
        Mission.query.with_entities(Mission.active_revision_no)
        .filter_by(id=mission.id)
        .with_for_update(read=True)
        .first()
    )
    if (
        selected is None
        or selected.active_revision_no not in (None, revision.revision_no)
        or (
            asset.manifest_metadata is not None
            and asset.manifest_metadata.get("sha256") != digest(asset.content)
        )
    ):
        return failure(*unavailable)
    team = (
        Teams.query.filter_by(id=user.team_id)
        .populate_existing()
        .with_for_update(read=True)
        .first()
    )
    user = (
        Users.query.filter_by(id=user.id)
        .populate_existing()
        .with_for_update(read=True)
        .first()
    )
    if (
        team is None
        or participant_denial(user, team, lock=True)
        or asset.section not in dict(visible_sections(revision, active[1]))
    ):
        return failure(*unavailable)

    response = send_file(
        BytesIO(asset.content),
        mimetype=asset.media_type,
        as_attachment=asset.kind != "illustration",
        download_name=asset.filename,
        conditional=False,
        etag=False,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@api.get("/staff/preview")
def staff_preview():
    from CTFd.plugins.kn1ghts.models import Mission, MissionRevision, Wave
    from CTFd.plugins.kn1ghts.projections import (
        mission_projection,
        mission_rows,
        stages_by_mission,
    )

    user = get_current_user()
    if user.type != "admin" or user.banned:
        return failure(403, "forbidden", "Staff access is required.")
    revision_id = request.args.get("revision_id", type=int)
    persona = request.args.get("persona")
    if not revision_id or persona not in ("team-a", "team-b"):
        return failure(
            422, "invalid_input", "Select a wave revision and synthetic persona."
        )
    wave_id = (
        db.session.query(Mission.wave_id)
        .join(MissionRevision, MissionRevision.mission_id == Mission.id)
        .filter(MissionRevision.id == revision_id)
        .scalar()
    )
    if wave_id is None:
        return failure(404, "not_found", "Wave revision not found.")
    first = stages_by_mission(synthetic=True)
    items = [
        projection
        for mission, revision, wave in mission_rows()
        .filter(Wave.id == wave_id)
        .order_by(Mission.slug)
        if (projection := mission_projection(mission, revision, wave, first))
        is not None
    ]
    return jsonify(success=True, data={"items": items})


@api.post("/stages/<int:ref>/attempt")
def stage_attempt(ref):
    from CTFd.api.v1.challenges import ChallengeAttempt
    from CTFd.plugins.kn1ghts.policy import START_AT as policy_start
    from CTFd.plugins.kn1ghts.policy import participant_denial, require_stage

    user = get_current_user()
    denied = participant_denial(user)
    if denied:
        return failure(*denied)
    if user.type == "admin":
        return failure(403, "staff_preview_required", "Use challenge preview as staff.")
    window = attempt_denial(lock=True, start=policy_start)
    if window:
        return failure(*window)
    require_stage(ref, lock=True, user=user)
    return ChallengeAttempt().post(stage_ref=ref)


@api.get("/stages/<int:ref>")
def stage_detail(ref):
    from CTFd.api.v1.challenges import Challenge
    from CTFd.plugins.kn1ghts.policy import participant_denial, require_stage

    user = get_current_user()
    if participant_denial(user):
        return failure(404, "not_found", "Stage not found.")
    require_stage(ref, user=user)
    result = Challenge().get(ref)
    if not isinstance(result, dict) or not result.get("success"):
        return result
    challenge = result["data"]
    return jsonify(
        success=True,
        data={
            "challenge_id": challenge["id"],
            "name": challenge["name"],
            "description": challenge["description"],
            "points": challenge["value"],
            "hints": challenge["hints"],
            "files": challenge["files"],
            "locked": challenge.get("locked"),
            "solution_id": challenge["solution_id"],
        },
    )


def phone_participant(user):
    from CTFd.plugins.kn1ghts.policy import participant_denial

    if user.type == "admin":
        return 403, "participant_required", "Use a participant account."
    return participant_denial(user)


def phone_page_args():
    cursor = request.args.get("cursor", "0")
    limit = request.args.get("limit", "25")
    if (
        re.fullmatch(r"[0-9]{1,18}", cursor) is None
        or re.fullmatch(r"[0-9]{1,2}", limit) is None
        or not 0 <= int(cursor) <= 2147483647
        or not 1 <= int(limit) <= 50
    ):
        raise ValueError("Invalid page cursor or limit.")
    return int(cursor), int(limit)


@api.get("/team")
@api.get("/teams", defaults={"directory": True})
def phone_team(directory=False):
    from CTFd.plugins.kn1ghts.phone import directory_page, own_team
    from CTFd.utils.config.visibility import accounts_visible, scores_visible

    user = get_current_user()
    if denied := phone_participant(user):
        return failure(*denied)
    if not directory:
        return jsonify(success=True, data=own_team(user))
    if not accounts_visible() or not scores_visible():
        return failure(
            403, "directory_unavailable", "The team directory is unavailable."
        )
    try:
        cursor, limit = phone_page_args()
    except ValueError as error:
        return failure(422, "invalid_input", str(error))
    return jsonify(success=True, data=directory_page(user, cursor, limit))


@api.get("/announcements")
def phone_inbox():
    from CTFd.plugins.kn1ghts.announcements import inbox

    user = get_current_user()
    if denied := phone_participant(user):
        return failure(*denied)
    try:
        cursor, limit = phone_page_args()
    except ValueError as error:
        return failure(422, "invalid_input", str(error))
    return jsonify(success=True, data=inbox(user, cursor, limit))


@api.post("/announcements/<int:announcement_id>/read")
def read_announcement(announcement_id):
    from CTFd.plugins.kn1ghts.announcements import mark_read

    user = get_current_user()
    if denied := phone_participant(user):
        return failure(*denied)
    if announcement_id > 2147483647:
        return failure(404, "not_found", "Announcement not found.")
    revision = request.json.get("revision")
    if (
        set(request.json) != {"revision"}
        or type(revision) is not int
        or not 1 <= revision <= 2147483647
    ):
        return failure(422, "invalid_input", "An announcement revision is required.")
    try:
        unread = mark_read(user, announcement_id, revision)
    except LookupError:
        db.session.rollback()
        return failure(404, "not_found", "Announcement not found.")
    return jsonify(success=True, data={"read": True, "unread_count": unread})


@api.post("/staff/announcements")
def staff_announcement():
    from sqlalchemy.exc import IntegrityError, OperationalError

    from CTFd.plugins.kn1ghts.announcements import (
        PublicationConflict,
        find_replay,
        publication_result,
        submit_publication,
    )

    staff = get_current_user()
    if staff.type != "admin":
        return failure(403, "forbidden", "Staff access is required.")
    try:
        row = submit_publication(request.json, staff.id)
        db.session.commit()
    except ValueError as error:
        db.session.rollback()
        return failure(422, "invalid_input", str(error))
    except LookupError:
        db.session.rollback()
        return failure(404, "not_found", "Announcement not found.")
    except (PublicationConflict, IntegrityError, OperationalError) as error:
        db.session.rollback()
        if isinstance(error, OperationalError) and error.orig.args[0] not in (
            1205,
            1213,
        ):
            raise
        try:
            row, _ = find_replay(request.json, staff.id)
        except PublicationConflict:
            row = None
        if row is None:
            return failure(
                409, "version_conflict", "Refresh and retry the announcement."
            )
    return jsonify(success=True, data=publication_result(row)), 201


def standings_page(items, **extra):
    from CTFd.plugins.kn1ghts.standings import paginate

    try:
        data = paginate(
            items, request.args.get("limit", "25"), request.args.get("cursor")
        )
    except ValueError:
        return failure(422, "invalid_input", "Supply a valid limit and cursor.")
    except LookupError:
        return failure(
            409,
            "stale_cursor",
            "The list changed. Refresh and start from the first page.",
        )
    return jsonify(success=True, data={**data, **extra})


def active_staff():
    user = get_current_user()
    return user is not None and user.type == "admin" and not user.banned


@api.get("/standings")
@api.get("/staff/standings", endpoint="staff_standings")
def standings():
    from CTFd.plugins.kn1ghts.standings import standings_view
    from CTFd.utils.config.visibility import accounts_visible, scores_visible

    staff = request.endpoint == "kn1ghts_api.staff_standings"
    user = get_current_user()
    if (staff and not active_staff()) or (
        not staff
        and (not accounts_visible() or not scores_visible() or (user and user.banned))
    ):
        return failure(403, "forbidden", "Standings are unavailable for this account.")
    rows, metadata = standings_view(staff=staff)
    items = [
        {"rank": rank, "name": row.name, "score": int(row.score)}
        for rank, row in enumerate(rows, 1)
    ]
    return standings_page(items, **metadata)


@api.post("/staff/standings/command")
def standings_command():
    from CTFd.plugins.kn1ghts.missions import text
    from CTFd.plugins.kn1ghts.standings import publish_standings

    if not active_staff():
        return failure(403, "forbidden", "Staff access is required.")
    action, version = request.json.get("action"), request.json.get("expected_version")
    if action not in ("unfreeze", "finalize") or type(version) is not int:
        return failure(
            422, "invalid_input", "Supply a standings command and expected version."
        )
    try:
        reason = text(request.json.get("reason"), 500)
    except ValueError:
        return failure(
            422, "invalid_input", "Supply a reason of at most 500 characters."
        )
    result = publish_standings(action, version, reason, g.kn1ghts_user_id)
    if result is None:
        return failure(
            409,
            "version_conflict",
            "Refresh and select an available standings transition.",
        )
    return jsonify(success=True, data=result)


@api.get("/wanted")
def wanted():
    from CTFd.plugins.locked.routes import published_records

    items = [
        {
            "id": item["id"],
            "team": item["team"],
            "status": item["status"],
            "appeal_status": item["appeal_status"],
            "disqualified": item["disqualified"],
            "summary": item["summary"],
        }
        for item in published_records(include_disqualification=True)
    ]
    return standings_page(items)


@api.route("/staff/completion", methods=["GET", "POST"])
def staff_completion():
    from CTFd.plugins.kn1ghts.completion import (
        configuration_data,
        configure_completion,
        get_policy,
    )

    user = get_current_user()
    if user.type != "admin" or user.banned:
        return failure(403, "forbidden", "Staff access is required.")
    if request.method == "GET":
        return jsonify(success=True, data=configuration_data(get_policy()))
    try:
        result = configure_completion(g.kn1ghts_user_id, request.json)
    except ValueError:
        db.session.rollback()
        return failure(
            422,
            "invalid_input",
            "Supply a valid mission set, final-release gate and reason.",
        )
    if result is None:
        return failure(
            409, "version_conflict", "Refresh the completion policy and retry."
        )
    return jsonify(success=True, data=result)


@api.route("/completion", methods=["GET", "POST"])
def completion():
    from CTFd.plugins.kn1ghts.completion import (
        OUTRO_CHECKPOINTS,
        advance_outro,
        get_policy,
        lock_completion_view,
        project,
    )
    from CTFd.plugins.kn1ghts.policy import participant_denial

    user = get_current_user()
    if user.type == "admin":
        return failure(
            403, "forbidden", "Participant completion requires a team account."
        )
    denied = participant_denial(user)
    if denied:
        return failure(*denied)
    if request.method == "GET":
        return jsonify(
            success=True, data=project(get_policy(), user.team_id, user_state(user.id))
        )

    data = request.json
    action, checkpoint = data.get("action"), data.get("checkpoint")
    if (
        action not in ("checkpoint", "skip", "complete")
        or type(data.get("expected_version")) is not int
        or (
            action == "checkpoint"
            and (
                type(checkpoint) is not int or not 0 <= checkpoint <= OUTRO_CHECKPOINTS
            )
        )
    ):
        return failure(
            422,
            "invalid_input",
            "Supply an outro action and completion policy version.",
        )
    policy, user, team, denied = lock_completion_view(user)
    if denied:
        return failure(*denied)
    if data["expected_version"] != policy.version:
        return failure(409, "version_conflict", "Refresh completion and retry.")
    state = user_state(user.id, lock=True)
    db.session.flush()
    result = project(policy, team.id, state, lock=True)
    if not result["eligible"]:
        db.session.rollback()
        return failure(
            403, "completion_required", "The required missions are not yet complete."
        )
    if not advance_outro(state, action, checkpoint):
        db.session.rollback()
        return failure(
            409,
            "checkpoint_conflict",
            "Refresh completion and retry the next checkpoint.",
        )
    result.update(outro_state=state.outro_state, checkpoint=state.outro_checkpoint)
    result["resume_outro"] = state.outro_state not in ("completed", "skipped")
    if not result["resume_outro"]:
        result["scene"] = None
    db.session.commit()
    return jsonify(success=True, data=result)
