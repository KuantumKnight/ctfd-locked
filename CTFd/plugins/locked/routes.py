import functools
import hmac
import ipaddress
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path

import nh3
from flask import (
    Blueprint,
    abort,
    current_app,
    jsonify,
    render_template,
    request,
    send_file,
    send_from_directory,
)
from sqlalchemy.exc import OperationalError
from werkzeug.exceptions import HTTPException

from CTFd.models import Challenges, Teams, Users, db
from CTFd.plugins import bypass_csrf_protection
from CTFd.utils.user import get_current_user, is_admin
from locked_core.security import public_destination

from . import service
from .models import (
    Appeal,
    Artifact,
    Assignment,
    Decision,
    Event,
    Grant,
    Incident,
    Instance,
    Job,
    LockedChallenge,
    Restriction,
    State,
    utcnow,
)

bp = Blueprint("locked", __name__)


def output(data, code=200):
    return jsonify(success=True, data=data), code


def retry_resource_transaction(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        for attempt in range(4):
            try:
                return view(*args, **kwargs)
            except OperationalError as exc:
                if db.engine.dialect.name not in ("mysql", "mariadb") or exc.orig.args[
                    0
                ] not in (1205, 1213):
                    raise
                db.session.rollback()
                if attempt < 3:
                    time.sleep((0.005 * (2**attempt)) + secrets.randbelow(10) / 1000)
        response = jsonify(success=False, error="Resource busy; refresh and retry")
        response.headers["Retry-After"] = "1"
        return response, 503

    return wrapped


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Expected a JSON object")
    return data


def admin(f):
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
            user = get_current_user()
            if user is None or user.type != "admin" or user.banned:
                abort(403)
        elif not is_admin():
            abort(403)
        return f(*args, **kwargs)

    return wrapped


def service_only(f):
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        expected = os.environ.get("LOCKED_SERVICE_TOKEN", "")
        supplied = request.headers.get("X-Locked-Service-Token", "")
        if len(expected) < 32 or not hmac.compare_digest(supplied, expected):
            abort(401)
        return f(*args, **kwargs)

    return bypass_csrf_protection(wrapped)


def plain_text(value, maximum=2000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        abort(400, "Required text is empty or exceeds its limit")
    value = nh3.clean(value, tags=set(), attributes={}, strip_comments=True).strip()
    if not value:
        abort(400, "Required plain text is empty")
    if (
        re.search(
            r"CTF\{|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b(?:\d{1,3}\.){3}\d{1,3}\b|Bearer\s",
            value,
            flags=re.IGNORECASE,
        )
        or "://" in value
    ):
        abort(
            400,
            "Public text must not contain flags, personal addresses, credentials, or URLs",
        )
    for token in re.findall(r"[0-9A-Fa-f:]{3,}(?:%[\w.-]+)?", value):
        if ":" in token:
            try:
                ipaddress.ip_address(token)
            except ValueError:
                continue
            abort(400, "Public text must not contain IP addresses")
    return value


def redact_flags(text):
    return re.sub(r"CTF\{[^}\r\n]{0,256}\}", "[redacted]", text)


def instance_json(row):
    return {
        "id": row.id,
        "status": row.status,
        "generation": row.generation,
        "expires_at": row.expires_at.isoformat() + "Z",
        "error": row.error,
    }


@bp.errorhandler(ValueError)
def bad_input(error):
    return jsonify(success=False, error=str(error)), 400


@bp.errorhandler(HTTPException)
def http_error(error):
    return jsonify(success=False, error=error.description), error.code


@bp.get("/plugins/locked/assets/<path:name>")
def assets(name):
    return send_from_directory(Path(__file__).parent / "assets", name)


@bp.get("/fair-play")
def fair_play():
    user = get_current_user()
    return render_template(
        "plugins/locked/templates/fair-play.html",
        records=published_records(),
        team_id=user.team_id if user else None,
    )


@bp.get("/fair-play/rules")
def rules():
    return render_template(
        "plugins/locked/templates/rules.html",
        retention_days=service.setting("retention_days", 30),
    )


def published_records(*, include_disqualification=False):
    from CTFd.utils import get_config

    end = get_config("end")
    if end and utcnow() > datetime.utcfromtimestamp(int(end)) + timedelta(
        days=service.setting("retention_days", 30)
    ):
        return []
    event_enabled = current_app.config.get("KN1GHTS_EVENT_ENABLED")
    decisions = Decision.query.filter_by(published=True)
    if event_enabled:
        from CTFd.plugins.kn1ghts.fairplay import (
            FairPlayReview,
            reviewed_public_decisions,
        )

        if get_config("account_visibility") != "public":
            return []
        decisions = (
            reviewed_public_decisions(decisions)
            .join(Teams, Teams.id == Decision.team_id)
            .filter(Teams.hidden.is_(False), Teams.banned.is_(False))
        )
    else:
        decisions = decisions.filter_by(overturned=False)
    rows = (
        decisions.order_by(Decision.decided_at.desc(), Decision.id.desc())
        .limit(200)
        .all()
    )
    records = [service.public_record(row) for row in rows]
    active = (
        dict(
            FairPlayReview.query.with_entities(
                FairPlayReview.decision_id,
                db.and_(
                    FairPlayReview.kind == "disqualify",
                    FairPlayReview.reviewer_id != FairPlayReview.proposer_id,
                ),
            )
            .filter(
                FairPlayReview.decision_id.in_([row.id for row in rows]),
                FairPlayReview.active.is_(True),
            )
            .all()
        )
        if event_enabled
        else {}
    )
    for row, item in zip(rows, records):
        if include_disqualification:
            item["disqualified"] = (
                not row.overturned
                and row.appeal_status != "overturned"
                and active.get(row.id) is True
            )
        if event_enabled:
            item["challenge"] = None
            appeal_status = item["appeal_status"]
            item["status"] = (
                "overturned"
                if appeal_status == "overturned"
                else (
                    "upheld"
                    if appeal_status == "upheld" or item["id"] in active
                    else "published"
                )
            )
            if appeal_status == "overturned":
                item.update(
                    summary="The decision was overturned on appeal.",
                    rule="",
                    penalty="",
                )
    return redact_record_names(records)


def redact_record_names(records):
    from CTFd.utils import get_config

    if not records:
        return records
    # Free-form summaries must also obey changing identity visibility settings.
    private_names = [
        t.name
        for t in Teams.query.all()
        if t.hidden or get_config("account_visibility") != "public"
    ]
    private_names += [
        c.name
        for c in Challenges.query.all()
        if current_app.config.get("KN1GHTS_EVENT_ENABLED")
        or c.state != "visible"
        or get_config("challenge_visibility") != "public"
        or c.requirements
    ]
    for item in records:
        for field in ("summary", "rule", "penalty"):
            if field not in item:
                continue
            for name in private_names:
                if name:
                    item[field] = re.sub(
                        re.escape(name), "[withheld]", item[field], flags=re.IGNORECASE
                    )
    return records


@bp.get("/api/v1/locked/records")
def records_api():
    return output(published_records())


@bp.post("/api/v1/locked/records/<int:decision_id>/appeal")
def appeal(decision_id):
    user, team = service.actor()
    team = service.lock_team(team.id)
    candidates = Decision.query.filter_by(
        id=decision_id, team_id=team.id, published=True, overturned=False
    )
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import authorize_appeal, owned_decisions

        authorize_appeal(user, team)
        candidates = owned_decisions(candidates)
    decision = candidates.with_for_update().first_or_404()
    if Appeal.query.filter_by(decision_id=decision.id).with_for_update().first():
        abort(
            409,
            "An appeal has already been submitted; contact the organizer for follow-up",
        )
    statement = payload().get("statement")
    if not isinstance(statement, str) or not 1 <= len(statement.strip()) <= 5000:
        abort(400, "Provide an appeal of at most 5000 characters")
    db.session.add(
        Appeal(
            decision_id=decision.id, user_id=user.id, statement=redact_flags(statement)
        )
    )
    decision.appeal_status = "under_appeal"
    service.event(
        "decision.appealed",
        team.id,
        user_id=user.id,
        details={"decision_id": decision.id},
    )
    db.session.commit()
    return output({"status": "under_appeal"}, 201)


@bp.get("/api/v1/locked/records/mine")
def my_records():
    _, team = service.actor()
    decisions = Decision.query.filter_by(team_id=team.id)
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import owned_decisions, retention_open

        if not retention_open():
            return output([])
        decisions = owned_decisions(decisions).filter(
            db.or_(Decision.published.is_(True), Decision.overturned.is_(True))
        )
    else:
        decisions = decisions.filter_by(published=True, overturned=False)
    records = [
        {
            "id": d.id,
            "category": d.category,
            "summary": (
                "The decision was overturned on appeal." if d.overturned else d.summary
            ),
            "appeal_status": d.appeal_status,
        }
        for d in decisions
    ]
    return output(
        redact_record_names(records)
        if current_app.config.get("KN1GHTS_EVENT_ENABLED")
        else records
    )


@bp.get("/api/v1/locked/restriction")
def restriction_status():
    _, team = service.actor()
    service.lock_team(team.id)
    row = service.restriction(team.id)
    db.session.commit()
    return output(
        {
            "restricted": bool(row.until),
            "until": row.until.isoformat() + "Z" if row.until else None,
        }
    )


@bp.route(
    "/api/v1/locked/challenges/<int:challenge_id>/artifact", methods=["GET", "POST"]
)
@retry_resource_transaction
def artifact(challenge_id):
    user, team, challenge = service.accessible(challenge_id)
    if not challenge.manifest.get("generator"):
        abort(404)
    issued = (
        service.assignment(team, challenge)
        if request.method == "POST"
        else service.current_assignment(team, challenge)
    )
    row = (
        Artifact.query.filter_by(assignment_id=issued.id).with_for_update().first()
        if issued
        else None
    )
    if not row and request.method == "POST":
        row = Artifact(assignment_id=issued.id)
        db.session.add(row)
        db.session.flush()
        service.enqueue("artifact", row.id, f"artifact:{row.id}")
        service.event("artifact.requested", team.id, challenge.id, user.id)
    elif row and row.status == "failed" and request.method == "POST":
        row.status, row.error = "queued", None
        service.enqueue(
            "artifact", row.id, f"artifact:{row.id}:retry:{secrets.token_hex(8)}"
        )
    db.session.commit()
    return output(
        {
            "status": row.status if row else "not_requested",
            "error": row.error if row else None,
            "download": f"/api/v1/locked/artifacts/{row.id}/download"
            if row and row.status == "ready"
            else None,
        }
    )


@bp.get("/api/v1/locked/artifacts/<int:artifact_id>/download")
def download(artifact_id):
    user, team = service.actor()
    row = Artifact.query.get_or_404(artifact_id)
    issued = Assignment.query.get(row.assignment_id)
    if issued.team_id != team.id:
        denied_access(team.id, user.id, issued.challenge_id, "artifact", artifact_id)
        abort(404)
    _, _, challenge = service.accessible(issued.challenge_id)
    db.session.refresh(row, with_for_update={"read": True})
    if (
        issued.revision != challenge.revision
        or row.status != "ready"
        or not row.location
    ):
        abort(409, "Artifact is not available for the current revision")
    root = Path(
        os.environ.get("LOCKED_ARTIFACT_ROOT", ".data/locked/artifacts")
    ).resolve()
    path = (root / row.location).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        abort(404)
    service.event(
        "artifact.delivered",
        team.id,
        challenge.id,
        user.id,
        details={"artifact_id": row.id},
    )
    response = send_file(
        path,
        as_attachment=True,
        download_name=row.filename,
        mimetype=row.content_type,
        conditional=False,
        etag=False,
    )
    db.session.commit()
    return response


def denied_access(team_id, user_id, challenge_id, resource, resource_id):
    service.lock_team(team_id)
    service.event(
        "access.denied",
        team_id,
        challenge_id,
        user_id,
        details={"resource": resource, "resource_id": resource_id},
    )
    recent = Event.query.filter(
        Event.team_id == team_id,
        Event.kind == "access.denied",
        Event.created_at >= utcnow() - timedelta(minutes=10),
    ).all()
    if len(recent) >= 3:
        service.incident(
            "cross_team_access",
            team_id,
            challenge_id,
            "Repeated authenticated requests were denied for resources owned by another team.",
            "Copied links, stale bookmarks, and mistyped IDs can explain denied requests.",
            [x.id for x in recent],
            confidence="direct_observation",
            key=f"access:{team_id}:{utcnow().strftime('%Y%m%d%H%M')[:-1]}",
        )
    db.session.commit()


def at_instance_limit(team_id):
    return (
        len(
            Instance.query.with_entities(Instance.id)
            .filter(
                Instance.team_id == team_id,
                Instance.status.in_(("queued", "starting", "running", "stopping")),
            )
            .with_for_update()
            .limit(2)
            .all()
        )
        >= 2
    )


@bp.route(
    "/api/v1/locked/challenges/<int:challenge_id>/instance", methods=["GET", "POST"]
)
@retry_resource_transaction
def instance(challenge_id):
    user, team, challenge = service.accessible(challenge_id)
    if not challenge.manifest.get("template"):
        abort(404)
    issued = (
        service.assignment(team, challenge)
        if request.method == "POST"
        else service.current_assignment(team, challenge)
    )
    row = (
        Instance.query.filter_by(assignment_id=issued.id).with_for_update().first()
        if issued
        else None
    )
    if request.method == "POST" and (
        not row or row.status in ("stopped", "expired", "failed")
    ):
        if at_instance_limit(team.id):
            abort(409, "Two active instances per team are allowed")
        if not row:
            row = Instance(
                assignment_id=issued.id,
                team_id=team.id,
                challenge_id=challenge.id,
                expires_at=utcnow() + timedelta(minutes=30),
            )
            db.session.add(row)
            db.session.flush()
        else:
            row.generation += 1
            row.status, row.error = "queued", None
            row.expires_at = utcnow() + timedelta(minutes=30)
        service.enqueue("instance", row.id, f"start:{row.id}:{row.generation}")
        service.event(
            "instance.requested", team.id, challenge.id, user.id, instance_id=row.id
        )
    db.session.commit()
    return output(instance_json(row) if row else {"status": "not_requested"})


@bp.post("/api/v1/locked/instances/<int:instance_id>/<action>")
@retry_resource_transaction
def instance_action(instance_id, action):
    user, team = service.actor()
    row = Instance.query.get_or_404(instance_id)
    if row.team_id != team.id:
        denied_access(team.id, user.id, row.challenge_id, "instance", instance_id)
        abort(404)
    _, _, challenge = service.accessible(row.challenge_id)
    db.session.refresh(row, with_for_update=True)
    if Assignment.query.get(row.assignment_id).revision != challenge.revision:
        abort(409, "Start the current revision's instance")
    if action == "extend":
        if row.status != "running" or row.expires_at <= utcnow():
            abort(409)
        row.expires_at = utcnow() + timedelta(minutes=30)
        service.enqueue(
            "extend", row.id, f"extend:{row.id}:{row.generation}:{secrets.token_hex(8)}"
        )
    elif action in ("reset", "stop"):
        if action == "stop" and row.status in ("stopping", "stopped", "expired"):
            return output(instance_json(row))
        allowed = ("running", "failed")
        if action == "stop":
            allowed += ("queued", "starting")
        if row.status not in allowed:
            abort(409)
        if action == "reset" and row.status == "failed" and at_instance_limit(team.id):
            abort(409, "Two active instances per team are allowed")
        row.generation += 1
        row.status = "queued" if action == "reset" else "stopping"
        if action == "reset":
            row.expires_at = utcnow() + timedelta(minutes=30)
        Grant.query.filter_by(instance_id=row.id).update({"revoked": True})
        service.enqueue(
            "instance" if action == "reset" else "stop",
            row.id,
            f"{action}:{row.id}:{row.generation}",
        )
    else:
        abort(404)
    service.event(
        "instance." + action, team.id, row.challenge_id, user.id, instance_id=row.id
    )
    db.session.commit()
    return output(instance_json(row))


@bp.post("/api/v1/locked/instances/<int:instance_id>/ticket")
@retry_resource_transaction
def ticket(instance_id):
    user, team = service.actor()
    row = Instance.query.get_or_404(instance_id)
    if row.team_id != team.id:
        denied_access(team.id, user.id, row.challenge_id, "gateway", instance_id)
        abort(404)
    _, _, challenge = service.accessible(row.challenge_id)
    db.session.refresh(row, with_for_update=True)
    if Assignment.query.get(row.assignment_id).revision != challenge.revision:
        abort(409, "Start the current revision's instance")
    protocol = challenge.manifest.get("protocol", "web")
    if row.status != "running" or row.expires_at <= utcnow():
        abort(409, "Instance is not running")
    token = secrets.token_urlsafe(32)
    db.session.add(
        Grant(
            digest=service.vault().digest(token),
            instance_id=row.id,
            generation=row.generation,
            user_id=user.id,
            team_id=team.id,
            kind="ticket",
            expires_at=utcnow() + timedelta(minutes=2),
        )
    )
    db.session.commit()
    gateway = os.environ.get("LOCKED_GATEWAY_DOMAIN", "localhost")
    port = os.environ.get("LOCKED_GATEWAY_PORT", "443")
    suffix = "" if port == "443" else ":" + str(int(port))
    return output(
        {
            "ticket": token,
            "instance_id": row.id,
            "protocol": protocol,
            "gateway": f"https://i{row.id}.{gateway}{suffix}",
            "expires_in": 120,
        }
    )


@bp.post("/api/v1/locked/service/authorize")
@service_only
def authorize_gateway():
    data = payload()
    token = data.get("token", "")
    if not isinstance(token, str) or len(token) > 256:
        abort(401)
    digest = service.vault().digest(token)
    preliminary = Grant.query.filter_by(digest=digest).first()
    if not preliminary or preliminary.instance_id != data.get("instance_id"):
        abort(401)
    row = Instance.query.get(preliminary.instance_id)
    if not row:
        abort(401)
    try:
        user, team, challenge = service.lock_resource(
            Users.query.get(preliminary.user_id),
            Teams.query.get(preliminary.team_id),
            row.challenge_id,
        )
    except HTTPException:
        abort(401)
    db.session.refresh(row, with_for_update={"read": True})
    grant = (
        Grant.query.filter_by(digest=digest)
        .populate_existing()
        .with_for_update(read=not data.get("exchange"))
        .first()
    )
    if (
        not grant
        or grant.revoked
        or grant.expires_at <= utcnow()
        or row.team_id != team.id
        or row.status != "running"
        or row.expires_at <= utcnow()
        or row.generation != grant.generation
        or Assignment.query.get(row.assignment_id).revision != challenge.revision
    ):
        abort(401)
    response = {
        "instance_id": row.id,
        "generation": row.generation,
        "team_id": team.id,
        "user_id": user.id,
        "protocol": challenge.manifest.get("protocol", "web"),
    }
    if data.get("exchange"):
        if grant.kind != "ticket" or grant.used_at:
            abort(401)
        grant.used_at = utcnow()
        session_token = secrets.token_urlsafe(32)
        expires = min(row.expires_at, utcnow() + timedelta(minutes=30))
        db.session.add(
            Grant(
                digest=service.vault().digest(session_token),
                instance_id=row.id,
                generation=row.generation,
                user_id=user.id,
                team_id=team.id,
                kind="session",
                expires_at=expires,
            )
        )
        response["token"] = session_token
        service.event(
            "gateway.connected", team.id, row.challenge_id, user.id, instance_id=row.id
        )
    elif grant.kind != "session":
        abort(401)
    db.session.commit()
    return output(response)


@bp.post("/api/v1/locked/service/events")
@service_only
def runner_event():
    data = payload()
    key = data.get("event_id")
    if not isinstance(key, str) or not 1 <= len(key) <= 64:
        abort(400)
    state = State.query.get("runner_heartbeat")
    if not state:
        state = State(key="runner_heartbeat", value={})
        db.session.add(state)
    state.value = {"at": utcnow().isoformat(), "capacity": data.get("capacity")}
    if data.get("kind") == "milestone":
        row = db.session.get(Instance, data.get("instance_id"))
        if not row or not service.assignment_challenge(
            db.session.get(Assignment, row.assignment_id)
        ):
            abort(409)
        db.session.refresh(row, with_for_update=True)
        if (
            row.status != "running"
            or row.expires_at <= utcnow()
            or data.get("generation") != row.generation
        ):
            abort(409)
        name = data.get("name")
        if not isinstance(name, str) or not re.fullmatch(
            r"[A-Za-z0-9_.:-]{1,64}", name
        ):
            abort(400)
        service.event(
            "challenge.milestone",
            row.team_id,
            row.challenge_id,
            instance_id=row.id,
            source="challenge_untrusted",
            details={"name": name},
            dedup_key="runner:" + key,
        )
    db.session.commit()
    return output({"accepted": True})


@bp.get("/admin/locked")
@admin
def dashboard():
    return render_template("plugins/locked/templates/admin.html")


@bp.get("/api/v1/locked/admin/incidents")
@admin
def incidents():
    query = Incident.query
    if request.args.get("status"):
        query = query.filter_by(status=request.args["status"])
    if request.args.get("team_id"):
        query = query.filter_by(team_id=int(request.args["team_id"]))
    limit = max(1, min(200, int(request.args.get("limit", 100))))
    rows = (
        query.order_by(Incident.id.desc())
        .offset(max(0, int(request.args.get("offset", 0))))
        .limit(limit)
    )
    return output([incident_json(row) for row in rows])


@bp.get("/api/v1/locked/admin/summary")
@admin
def incident_summary():
    return output(
        {
            "open": Incident.query.filter(
                Incident.status.in_(("open", "acknowledged", "investigating"))
            ).count()
        }
    )


def incident_json(row):
    team = Teams.query.get(row.team_id)
    decision = Decision.query.filter_by(incident_id=row.id).first()
    actions = (
        ["Foreign flag rejected"]
        if row.category == "foreign_flag"
        else ["Queued for administrator review"]
    )
    restrictions = (
        Event.query.filter(
            Event.team_id == row.team_id,
            Event.kind.in_(
                ("restriction.applied", "restriction.released", "restriction.expired")
            ),
            Event.created_at >= row.created_at,
        )
        .order_by(Event.id.desc())
        .limit(5)
        .all()
        if row.team_id > 0
        else []
    )
    telemetry = None
    if row.category == "missing_milestone":
        challenge = LockedChallenge.query.get(row.challenge_id)
        heartbeat = State.query.get("runner_heartbeat")
        telemetry = {
            "configured_milestone": challenge.manifest.get("milestone")
            if challenge
            else None,
            "observed_events": Event.query.filter_by(
                team_id=row.team_id,
                challenge_id=row.challenge_id,
                kind="challenge.milestone",
            ).count(),
            "runner_heartbeat": heartbeat.value if heartbeat else None,
            "coverage": "Optional untrusted challenge telemetry; delivery or instrumentation gaps are possible",
        }
    return {
        "id": row.id,
        "team_id": row.team_id,
        "team": redact_flags(team.name) if team else "Operational alert",
        "owner_team_id": row.owner_team_id,
        "challenge_id": row.challenge_id,
        "created_at": row.created_at.isoformat() + "Z",
        "category": row.category,
        "severity": row.severity,
        "confidence": row.confidence,
        "explanation": row.explanation,
        "alternative": row.alternative,
        "evidence": row.evidence,
        "status": row.status,
        "notes": row.notes,
        "decision_id": decision.id if decision else None,
        "actions": actions,
        "restriction_events": [
            {"id": e.id, "kind": e.kind, "at": e.created_at.isoformat() + "Z"}
            for e in restrictions
        ],
        "telemetry": telemetry,
    }


@bp.get("/api/v1/locked/admin/timeline")
@admin
def timeline():
    query = Event.query
    for field in ("team_id", "challenge_id"):
        if request.args.get(field):
            query = query.filter(getattr(Event, field) == int(request.args[field]))
    if request.args.get("ids"):
        ids = [int(x) for x in request.args["ids"].split(",")[:200]]
        query = query.filter(Event.id.in_(ids))
    rows = query.order_by(Event.id.desc()).limit(200).all()
    return output(
        [
            {
                "id": e.id,
                "at": e.created_at.isoformat() + "Z",
                "kind": e.kind,
                "user_id": e.user_id,
                "team_id": e.team_id,
                "challenge_id": e.challenge_id,
                "instance_id": e.instance_id,
                "source": e.source,
                "details": e.details,
                "correlation_id": e.correlation_id,
            }
            for e in rows
        ]
    )


@bp.patch("/api/v1/locked/admin/incidents/<int:incident_id>")
@admin
def review(incident_id):
    row = Incident.query.filter_by(id=incident_id).with_for_update().first_or_404()
    data = payload()
    status = data.get("status", row.status)
    if status not in (
        "open",
        "acknowledged",
        "investigating",
        "dismissed",
        "confirmed",
    ):
        abort(400)
    if status == "confirmed" and row.team_id <= 0:
        abort(409, "Operational alerts cannot be confirmed as team violations")
    notes = data.get("notes", row.notes)
    if not isinstance(notes, str) or len(notes) > 5000:
        abort(400)
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import may_review

        may_review(row, status)
    row.status, row.notes = status, redact_flags(notes)
    decision = Decision.query.filter_by(incident_id=row.id).with_for_update().first()
    if decision and decision.published and status != "confirmed":
        decision.published = False
        service.event(
            "decision.unpublish",
            row.team_id,
            user_id=get_current_user().id,
            details={
                "decision_id": decision.id,
                "reason": "Incident is no longer confirmed",
            },
        )
    service.event(
        "incident.reviewed",
        row.team_id,
        user_id=get_current_user().id,
        details={"incident_id": row.id, "status": status},
    )
    db.session.commit()
    return output(incident_json(row))


@bp.post("/api/v1/locked/admin/incidents/<int:incident_id>/decision")
@admin
def decision_create(incident_id):
    incident = Incident.query.filter_by(id=incident_id).with_for_update().first_or_404()
    if incident.team_id <= 0 or incident.category == "operational_failure":
        abort(409, "Operational alerts cannot become public competition violations")
    if incident.status != "confirmed":
        abort(409, "Confirm the incident before recording a decision")
    if (
        Decision.query.filter_by(incident_id=incident.id)
        .with_for_update(read=True)
        .first()
    ):
        abort(409, "A decision already exists")
    data = payload()
    row = Decision(
        incident_id=incident.id,
        team_id=incident.team_id,
        challenge_id=incident.challenge_id,
        category=incident.category,
        rule=plain_text(data.get("rule")),
        summary=plain_text(data.get("summary")),
        penalty=plain_text(data.get("penalty"), 500),
    )
    db.session.add(row)
    db.session.flush()
    details = {"decision_id": row.id}
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import register_review

        details["sanction"] = register_review(row, get_current_user(), data)
    service.event(
        "decision.created",
        row.team_id,
        user_id=get_current_user().id,
        details=details,
    )
    db.session.commit()
    return output({"id": row.id, "published": False}, 201)


@bp.get("/api/v1/locked/admin/decisions")
@admin
def decisions():
    rows = Decision.query.order_by(Decision.id.desc()).limit(200).all()
    reviews = {}
    if current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        from CTFd.plugins.kn1ghts.fairplay import FairPlayReview, approval_view

        reviews = {
            r.decision_id: approval_view(r)
            for r in FairPlayReview.query.filter(
                FairPlayReview.decision_id.in_([row.id for row in rows])
            )
        }
    return output(
        [
            dict(
                service.public_record(d),
                published=d.published,
                overturned=d.overturned,
                incident_id=d.incident_id,
                team_id=d.team_id,
                sanction=reviews.get(d.id),
                appeal=(
                    Appeal.query.filter_by(decision_id=d.id).first().statement
                    if Appeal.query.filter_by(decision_id=d.id).first()
                    else None
                ),
            )
            for d in rows
        ]
    )


@bp.patch("/api/v1/locked/admin/decisions/<int:decision_id>")
@admin
def decision_update(decision_id):
    event_enabled = current_app.config.get("KN1GHTS_EVENT_ENABLED")
    if event_enabled:
        identity = (
            Decision.query.with_entities(Decision.team_id, Decision.incident_id)
            .filter_by(id=decision_id)
            .first_or_404()
        )
        service.lock_team(identity.team_id)
        Incident.query.filter_by(
            id=identity.incident_id
        ).with_for_update().first_or_404()
    row = Decision.query.filter_by(id=decision_id).with_for_update().first_or_404()
    data = payload()
    action = data.get("action", "edit")
    previous = {
        "rule": row.rule,
        "summary": row.summary,
        "penalty": row.penalty,
        "published": row.published,
        "appeal_status": row.appeal_status,
    }
    details = {}
    if event_enabled:
        from CTFd.plugins.kn1ghts.fairplay import update_reviewed_decision

        details = update_reviewed_decision(
            row, get_current_user(), action, data, plain_text
        )
    elif action == "publish":
        if row.overturned or Incident.query.get(row.incident_id).status != "confirmed":
            abort(409, "Only confirmed decisions can be published")
        row.published, row.published_at = True, utcnow()
    elif action == "unpublish":
        row.published = False
    elif action in ("overturn", "uphold"):
        resolution = plain_text(data.get("resolution"))
        appeal = Appeal.query.filter_by(decision_id=row.id).first()
        if appeal:
            appeal.resolution = resolution
        if action == "overturn":
            row.overturned, row.published, row.appeal_status = True, False, "overturned"
        else:
            row.appeal_status = "upheld"
    elif action == "edit":
        for field in ("rule", "summary", "penalty"):
            if field in data:
                setattr(
                    row,
                    field,
                    plain_text(data[field], 500 if field == "penalty" else 2000),
                )
    else:
        abort(400)
    service.event(
        "decision." + action,
        row.team_id,
        user_id=get_current_user().id,
        details={
            "decision_id": row.id,
            **details,
            "previous": previous,
            "current": {
                "rule": row.rule,
                "summary": row.summary,
                "penalty": row.penalty,
                "published": row.published,
                "appeal_status": row.appeal_status,
            },
        },
    )
    db.session.commit()
    if event_enabled:
        from CTFd.cache import clear_standings

        clear_standings()
    return output(
        {
            "id": row.id,
            "published": row.published,
            "appeal_status": row.appeal_status,
            **details,
        }
    )


@bp.post("/api/v1/locked/admin/teams/<int:team_id>/release")
@admin
def release(team_id):
    Teams.query.get_or_404(team_id)
    service.release(team_id, get_current_user().id)
    db.session.commit()
    return output({"released": True})


@bp.post("/api/v1/locked/admin/challenges/<int:challenge_id>/revision")
@admin
def revision(challenge_id):
    row = (
        LockedChallenge.query.filter_by(id=challenge_id)
        .with_for_update()
        .first_or_404()
    )
    data = payload()
    if data.get("confirm") is not True:
        abort(400, "Explicit confirmation is required to publish a revision")
    row.manifest = service.validate_manifest(data.get("manifest"))
    row.revision += 1
    for instance in Instance.query.filter(
        Instance.challenge_id == row.id,
        Instance.status.in_(("queued", "starting", "running", "stopping", "failed")),
    ).with_for_update():
        instance.status = "stopping"
        instance.generation += 1
        Grant.query.filter_by(instance_id=instance.id).update({"revoked": True})
        service.enqueue(
            "stop", instance.id, f"revision-stop:{instance.id}:{instance.generation}"
        )
    service.event(
        "challenge.revised",
        challenge_id=row.id,
        user_id=get_current_user().id,
        details={"revision": row.revision},
    )
    db.session.commit()
    from CTFd.cache import clear_challenges

    clear_challenges()
    return output({"revision": row.revision})


@bp.route("/api/v1/locked/admin/settings", methods=["GET", "PATCH"])
@admin
def settings():
    row = State.query.get("settings")
    if not row:
        row = State(key="settings", value={})
        db.session.add(row)
    if request.method == "PATCH":
        data = payload()
        values = dict(row.value)
        for key, value in data.items():
            if key == "webhook_url":
                if value:
                    public_destination(
                        value, os.environ.get("LOCKED_WEBHOOK_HOSTS", "").split(",")
                    )
                values["webhook_cipher"] = (
                    service.vault().encrypt(value) if value else None
                )
            elif key == "webhook_format" and value in ("generic", "slack", "discord"):
                values[key] = value
            elif key in (
                "retention_days",
                "timing_window_minutes",
                "timing_gap_seconds",
                "timing_challenges",
            ):
                if (
                    not isinstance(value, int)
                    or isinstance(value, bool)
                    or not 1 <= value <= 365
                ):
                    abort(400)
                values[key] = value
            else:
                abort(400, "Unsupported setting")
        row.value = values
        service.event(
            "settings.updated",
            user_id=get_current_user().id,
            details={"fields": list(data)},
        )
        db.session.commit()
    safe = {k: v for k, v in row.value.items() if k != "webhook_cipher"}
    safe["webhook_configured"] = bool(row.value.get("webhook_cipher"))
    return output(safe)


@bp.post("/api/v1/locked/admin/webhook/test")
@admin
def webhook_test():
    e = service.event("webhook.test", user_id=get_current_user().id)
    service.enqueue("event_webhook", e.id, f"test:{e.id}")
    db.session.commit()
    return output({"queued": True})


@bp.get("/api/v1/locked/admin/health")
@admin
def health():
    heartbeat = State.query.get("runner_heartbeat")
    worker = State.query.get("worker_heartbeat")
    return output(
        {
            "runner": heartbeat.value if heartbeat else None,
            "worker": worker.value if worker else None,
            "pending_jobs": Job.query.filter(
                Job.status.in_(("pending", "processing"))
            ).count(),
            "failed_jobs": [
                {"id": j.id, "kind": j.kind, "attempts": j.attempts, "error": j.error}
                for j in Job.query.filter_by(status="failed").limit(50)
            ],
            "deliveries": [
                {
                    "id": j.id,
                    "status": j.status,
                    "attempts": j.attempts,
                    "next_attempt": j.available_at.isoformat() + "Z",
                    "error": j.error,
                }
                for j in Job.query.filter(Job.kind.in_(("webhook", "event_webhook")))
                .order_by(Job.id.desc())
                .limit(20)
            ],
            "restrictions": [
                {"team_id": r.team_id, "until": r.until.isoformat() + "Z"}
                for r in Restriction.query.filter(Restriction.until > utcnow())
            ],
        }
    )


@bp.post("/api/v1/locked/admin/jobs/<int:job_id>/retry")
@admin
def retry_job(job_id):
    row = Job.query.filter_by(id=job_id).with_for_update().first_or_404()
    if row.status != "failed":
        abort(409, "Only failed jobs can be retried")
    if row.kind == "artifact":
        artifact = Artifact.query.filter_by(id=row.object_id).with_for_update().first()
        if not artifact or artifact.status != "failed":
            abort(409, "Artifact job has been superseded")
        artifact.status, artifact.error = "queued", None
    elif row.kind == "instance":
        instance = Instance.query.filter_by(id=row.object_id).with_for_update().first()
        generation = int(row.dedup_key.rsplit(":", 1)[1])
        if (
            not instance
            or instance.status != "failed"
            or instance.generation != generation
        ):
            abort(409, "Instance job has been superseded")
        instance.status, instance.error = "queued", None
    row.status, row.error, row.attempts, row.available_at = "pending", None, 0, utcnow()
    service.event(
        "job.retried", user_id=get_current_user().id, details={"job_id": row.id}
    )
    db.session.commit()
    return output({"queued": True})
