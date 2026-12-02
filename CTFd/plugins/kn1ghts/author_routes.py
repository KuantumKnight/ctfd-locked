from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy.exc import IntegrityError, OperationalError

from CTFd.models import db
from CTFd.plugins.kn1ghts import authors
from CTFd.plugins.kn1ghts.api import failure, session_error
from CTFd.plugins.kn1ghts.author_manifest import InvalidManifest, validate_manifest
from CTFd.plugins.kn1ghts.missions import MissionConflict, text
from CTFd.plugins.kn1ghts.models import AuthorDraft, Mission
from CTFd.utils.user import get_current_user

author_api = Blueprint("authoring", __name__)
for status_code in (401, 403, 404):
    author_api.register_error_handler(status_code, session_error)


@author_api.before_request
def authorize():
    user = get_current_user()
    if user.banned or request.headers.get("Authorization"):
        abort(403)
    if request.endpoint.startswith("kn1ghts_api.authoring.staff_"):
        if user.type != "admin":
            abort(403)
    else:
        g.author_grant = authors.author_grant(
            user.id, lock=request.method in ("POST", "PATCH")
        )


@author_api.errorhandler(InvalidManifest)
def manifest_error(error):
    db.session.rollback()
    response, status = failure(
        422, "invalid_manifest", "Correct the highlighted fields."
    )
    data = response.get_json()
    data["error"]["details"] = error.details
    return jsonify(data), status


@author_api.errorhandler(ValueError)
def input_error(error):
    db.session.rollback()
    if isinstance(error, MissionConflict):
        return failure(
            409, "version_conflict", "Refresh the draft and wave before retrying."
        )
    return failure(422, "invalid_input", "Use the documented request fields.")


@author_api.errorhandler(OperationalError)
@author_api.errorhandler(IntegrityError)
def write_conflict(error):
    db.session.rollback()
    return failure(
        409, "version_conflict", "Refresh the draft and wave before retrying."
    )


def body(required, optional=()):
    data = request.json
    if not set(required) <= data.keys() or data.keys() - set(required) - set(optional):
        raise ValueError()
    return data


def draft_response(draft, *, operator=False, status=200, commit=False):
    data = authors.serialize(draft, operator=operator)
    if commit:
        db.session.commit()
    return jsonify(success=True, data=data), status


@author_api.get("/author/drafts")
@author_api.get("/staff/author-drafts", endpoint="staff_list")
def list_drafts():
    operator = request.endpoint.endswith(".staff_list")
    items = authors.drafts(None if operator else g.kn1ghts_user_id).order_by(
        AuthorDraft.id
    )
    return jsonify(
        success=True,
        data={"items": [authors.serialize(row, detail=False) for row in items]},
    )


@author_api.post("/author/drafts")
def create():
    draft = authors.create_draft(body({"slug"})["slug"], g.kn1ghts_user_id)
    return draft_response(draft, status=201, commit=True)


@author_api.get("/author/drafts/<int:draft_id>")
def detail(draft_id):
    return draft_response(authors.get_draft(draft_id, g.kn1ghts_user_id))


@author_api.patch("/author/drafts/<int:draft_id>")
@author_api.post("/author/drafts/<int:draft_id>/submit", endpoint="submit")
def save_or_submit(draft_id):
    draft = authors.get_draft(draft_id, g.kn1ghts_user_id, lock=True)
    if request.method == "PATCH":
        data = body({"expected_version", "manifest"})
        authors.check_version(data["expected_version"], draft.version)
        authors.save(draft, g.author_grant, data["manifest"])
    else:
        authors.check_version(
            body({"expected_version"})["expected_version"], draft.version
        )
        authors.submit(draft, g.author_grant)
    return draft_response(draft, commit=True)


@author_api.post("/author/validate")
def validate():
    validate_manifest(body({"manifest"})["manifest"], g.author_grant)
    return jsonify(success=True, data={"valid": True})


@author_api.get("/author/drafts/<int:draft_id>/preview")
@author_api.get("/staff/author-drafts/<int:draft_id>/preview", endpoint="staff_preview")
def draft_preview(draft_id):
    operator = request.endpoint.endswith(".staff_preview")
    draft = authors.get_draft(draft_id, None if operator else g.kn1ghts_user_id)
    if operator and draft.state == "draft":
        abort(404)
    persona = request.args.get("persona")
    if persona not in ("anonymous", "sealed", "eligible"):
        raise ValueError()
    return jsonify(success=True, data=authors.preview(draft, persona))


@author_api.post("/staff/authors/<int:user_id>/grant")
def staff_grant(user_id):
    if not authors.valid_id(user_id):
        abort(404)
    data = body({"enabled", "challenge_ids", "reason"})
    result = authors.set_grant(
        g.kn1ghts_user_id,
        user_id,
        data["enabled"],
        data["challenge_ids"],
        text(data["reason"], 500),
    )
    db.session.commit()
    return jsonify(success=True, data=result)


@author_api.get("/staff/author-drafts/<int:draft_id>")
def staff_detail(draft_id):
    return draft_response(authors.get_draft(draft_id), operator=True)


@author_api.get("/staff/author-drafts/<int:draft_id>/impact")
def staff_impact(draft_id):
    draft = authors.get_draft(draft_id)
    revision_id = request.args.get("revision_id", type=int)
    if not authors.valid_id(revision_id):
        raise ValueError()
    revision = authors.revision_for(draft.mission_id, revision_id)
    return jsonify(
        success=True,
        data=authors.impact(db.session.get(Mission, draft.mission_id), revision),
    )


@author_api.post("/staff/author-drafts/<int:draft_id>/command")
def staff_command(draft_id):
    draft = authors.get_draft(draft_id, lock=True)
    data = body(
        {"action", "expected_version", "reason"},
        {"expected_wave_version", "wave_id", "revision_id"},
    )
    action, reason = data["action"], text(data["reason"], 500)
    authors.check_version(data["expected_version"], draft.version)
    actor_id = g.kn1ghts_user_id
    wave_version = data.get("expected_wave_version")
    if action == "reject":
        body({"action", "expected_version", "reason"})
        if draft.state != "submitted" or actor_id == draft.author_id:
            raise MissionConflict()
        draft.state = "rejected"
        authors.record(draft, actor_id, "reject", reason=reason)
    elif action == "approve":
        body(
            {"action", "expected_version", "reason", "wave_id"},
            {"expected_wave_version"},
        )
        wave_id = data["wave_id"]
        if wave_id is None:
            if "expected_wave_version" in data:
                raise ValueError()
        elif not (authors.valid_id(wave_id) and authors.valid_id(wave_version)):
            raise ValueError()
        authors.approve(draft, actor_id, wave_id, wave_version, reason)
    elif action in ("activate", "rollback", "withdraw"):
        required = {"action", "expected_version", "reason", "expected_wave_version"}
        if action != "withdraw":
            required.add("revision_id")
        body(required)
        revision_id = data.get("revision_id")
        if not authors.valid_id(wave_version) or (
            action != "withdraw" and not authors.valid_id(revision_id)
        ):
            raise ValueError()
        authors.edit_publication(
            draft, actor_id, action, revision_id, wave_version, reason
        )
    else:
        raise ValueError()
    return draft_response(draft, operator=True, commit=True)
