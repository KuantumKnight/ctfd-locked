"""Transactions and policy. Caller holds the team's row lock for mutations."""
import re
import secrets
import uuid
from datetime import timedelta

from flask import abort, current_app, g, has_request_context
from sqlalchemy import func
from sqlalchemy.dialects.mysql import insert as mysql_insert
from werkzeug.exceptions import HTTPException

from CTFd.models import Challenges, Solves, Teams, Users, db
from CTFd.plugins.kn1ghts.onboarding import lock_row
from CTFd.plugins.kn1ghts.policy import participant_denial, require_stage
from CTFd.utils import get_config
from CTFd.utils.config import is_teams_mode
from CTFd.utils.dates import ctf_ended, ctf_paused, ctftime
from CTFd.utils.user import get_current_user
from locked_core.sdk import GENERATORS

from .models import (
    Assignment,
    Event,
    Incident,
    Job,
    LockedChallenge,
    Restriction,
    State,
    utcnow,
)


def vault():
    return current_app.extensions["locked"]["vault"]


def setting(name, default):
    row = State.query.get("settings")
    return (row.value if row else {}).get(name, default)


def lock_team(team_id):
    if db.engine.dialect.name == "sqlite":
        lock_row(db.session, Teams.__table__, team_id)
    return (
        Teams.query.filter_by(id=team_id)
        .populate_existing()
        .with_for_update()
        .first_or_404()
    )


def actor():
    user = get_current_user()
    if not user:
        abort(401)
    # Query fresh membership rather than relying on cached team/session attributes.
    user = Users.query.get(user.id)
    team = Teams.query.get(user.team_id) if user and user.team_id else None
    if not user or not is_teams_mode() or not team or user.banned or team.banned:
        abort(403, "An active team is required")
    return user, team


def resource_allowed(user, team, challenge, live=True, lock=False):
    require_stage(challenge.id if challenge else None, lock=lock, user=user)
    denied = participant_denial(user, team)
    if denied:
        abort(403, denied[2])
    if (
        not challenge
        or challenge.state != "visible"
        or get_config("challenge_visibility") == "admins"
    ):
        abort(404)
    if get_config("verify_emails") and not user.verified:
        abort(403, "Verify your email before accessing challenge resources")
    if live and (not ctftime() or ctf_paused() or ctf_ended()):
        abort(403, "Challenge resources are available during the competition")
    prerequisites = (challenge.requirements or {}).get("prerequisites", [])
    existing = {
        c.id for c in Challenges.query.filter(Challenges.id.in_(prerequisites)).all()
    }
    solved = {s.challenge_id for s in Solves.query.filter_by(team_id=team.id).all()}
    if not existing.issubset(solved):
        abort(404)


def accessible(challenge_id, live=True):
    user, team = actor()
    return lock_resource(user, team, challenge_id, live)


def lock_resource(user, team, challenge_id, live=True):
    if not user or not team or not is_teams_mode() or user.team_id != team.id:
        abort(403, "An active team is required")
    require_stage(challenge_id, lock=True, user=user)
    team = lock_team(team.id)
    user = (
        Users.query.filter_by(id=user.id)
        .populate_existing()
        .with_for_update(read=True)
        .first_or_404()
    )
    if user.team_id != team.id or user.banned or team.banned:
        abort(403, "An active team is required")
    challenge = (
        LockedChallenge.query.filter_by(id=challenge_id)
        .populate_existing()
        .with_for_update(read=True)
        .first()
    )
    resource_allowed(user, team, challenge, live)
    return user, team, challenge


def assignment_challenge(issued):
    """Workers authorize team-owned work against the current event and assignment."""
    enabled = current_app.config.get("KN1GHTS_EVENT_ENABLED")
    try:
        if enabled:
            require_stage(issued.challenge_id, lock=True, team_id=issued.team_id)
            team = lock_team(issued.team_id)
        challenge = (
            LockedChallenge.query.filter_by(id=issued.challenge_id)
            .populate_existing()
            .with_for_update(read=True)
            .first()
        )
        if not challenge or challenge.revision != issued.revision:
            return None
        if not enabled:
            return challenge
        if team.banned:
            return None
        for user in (
            Users.query.filter_by(team_id=team.id, banned=False, type="user")
            .populate_existing()
            .with_for_update(read=True)
        ):
            try:
                resource_allowed(user, team, challenge)
            except HTTPException:
                continue
            return challenge
    except HTTPException:
        return None
    return None


def current_assignment(team, challenge):
    return (
        Assignment.query.filter_by(
            team_id=team.id, challenge_id=challenge.id, revision=challenge.revision
        )
        .with_for_update()
        .first()
    )


def event(
    kind,
    team_id=None,
    challenge_id=None,
    user_id=None,
    details=None,
    instance_id=None,
    source="platform",
    dedup_key=None,
):
    if dedup_key:
        previous = Event.query.filter_by(dedup_key=dedup_key).with_for_update().first()
        if previous:
            return previous
    row = Event(
        kind=kind,
        team_id=team_id,
        user_id=user_id,
        challenge_id=challenge_id,
        instance_id=instance_id,
        source=source,
        details=details or {},
        correlation_id=getattr(g, "locked_correlation", None)
        if has_request_context()
        else str(uuid.uuid4()),
        dedup_key=dedup_key,
    )
    if not row.correlation_id:
        row.correlation_id = str(uuid.uuid4())
    db.session.add(row)
    db.session.flush()
    return row


def enqueue(kind, object_id, key):
    existing = Job.query.filter_by(dedup_key=key).first()
    if not existing:
        db.session.add(Job(kind=kind, object_id=object_id, dedup_key=key))


def incident(
    category,
    team_id,
    challenge_id,
    explanation,
    alternative,
    evidence,
    severity="medium",
    confidence="inference",
    owner=None,
    key=None,
):
    if key:
        old = Incident.query.filter_by(dedup_key=key).first()
        if old:
            return old
    row = Incident(
        team_id=team_id,
        owner_team_id=owner,
        challenge_id=challenge_id,
        category=category,
        severity=severity,
        confidence=confidence,
        explanation=explanation,
        alternative=alternative,
        evidence=evidence,
        event_id=evidence[-1] if evidence else None,
        dedup_key=key,
    )
    db.session.add(row)
    db.session.flush()
    if severity == "high":
        enqueue("webhook", row.id, f"incident:{row.id}")
    return row


def assignment(team, challenge):
    row = current_assignment(team, challenge)
    if not row:
        flag = vault().new_flag()
        row = Assignment(
            team_id=team.id,
            challenge_id=challenge.id,
            revision=challenge.revision,
            flag_cipher=vault().encrypt(flag),
            flag_digest=vault().digest(flag),
            seed_cipher=vault().encrypt(secrets.token_hex(32)),
        )
        db.session.add(row)
        db.session.flush()
        event(
            "assignment.issued",
            team.id,
            challenge.id,
            details={"assignment_id": row.id, "revision": row.revision},
        )
    return row


def restriction(team_id):
    query = Restriction.query.filter_by(team_id=team_id)
    if db.session.get(Restriction, team_id) is None:
        if db.engine.dialect.name == "mysql":
            # Avoid next-key gap locks when first requests create different teams' rows.
            insert = mysql_insert(Restriction).values(team_id=team_id)
            db.session.execute(
                insert.on_duplicate_key_update(team_id=insert.inserted.team_id)
            )
        else:
            db.session.add(Restriction(team_id=team_id))
            db.session.flush()
    row = query.populate_existing().with_for_update().one()
    if row.until and row.until <= utcnow():
        row.reset_at = row.until
        row.reset_event_id = (
            db.session.query(func.max(Event.id)).with_for_update().scalar() or 0
        )
        row.until = None
        release = event("restriction.expired", team_id)
        enqueue("event_webhook", release.id, f"release:{release.id}")
    return row


def release(team_id, user_id):
    lock_team(team_id)
    row = restriction(team_id)
    row.until, row.reset_at = None, utcnow()
    row.reset_event_id = (
        db.session.query(func.max(Event.id)).with_for_update().scalar() or 0
    )
    e = event("restriction.released", team_id, user_id=user_id)
    enqueue("event_webhook", e.id, f"release:{e.id}")


def check_flag(team, challenge, provided, user_id):
    issued = Assignment.query.filter_by(flag_digest=vault().digest(provided)).first()
    own = Assignment.query.filter_by(
        team_id=team.id, challenge_id=challenge.id, revision=challenge.revision
    ).first()
    correct = bool(own and issued and own.id == issued.id)
    e = event(
        "submission.checked",
        team.id,
        challenge.id,
        user_id,
        details={"outcome": "correct" if correct else "incorrect"},
    )
    if issued and issued.team_id != team.id:
        e.kind = "submission.foreign"
        e.details = {
            "assignment_id": issued.id,
            "owner_team_id": issued.team_id,
            "issued_challenge_id": issued.challenge_id,
            "outcome": "incorrect",
        }
        issuance = (
            Event.query.filter_by(
                kind="assignment.issued",
                team_id=issued.team_id,
                challenge_id=issued.challenge_id,
            )
            .filter(Event.details["assignment_id"].as_integer() == issued.id)
            .first()
        )
        incident(
            "foreign_flag",
            team.id,
            challenge.id,
            f"Team {team.id} submitted a flag issued to team {issued.team_id} "
            f"for challenge {issued.challenge_id}.",
            "This establishes flag exposure or transfer, not who intentionally shared it. "
            "Investigate accidental exposure and challenge isolation failures.",
            ([issuance.id] if issuance else []) + [e.id],
            "high",
            "direct_observation",
            issued.team_id,
            f"foreign:{team.id}:{issued.id}",
        )
        row = restriction(team.id)
        since = max(row.reset_at, utcnow() - timedelta(minutes=10))
        recent = (
            Event.query.filter(
                Event.team_id == team.id,
                Event.kind == "submission.foreign",
                Event.id > row.reset_event_id,
                Event.created_at >= since,
            )
            .with_for_update()
            .all()
        )
        unique_flags = {entry.details["assignment_id"] for entry in recent}
        if len(unique_flags) >= 3 and not row.until:
            row.until = utcnow() + timedelta(minutes=10)
            r = event(
                "restriction.applied",
                team.id,
                details={
                    "until": row.until.isoformat() + "Z",
                    "reason": "Three distinct foreign flags within ten minutes",
                    "evidence_ids": [entry.id for entry in recent],
                },
            )
            enqueue("event_webhook", r.id, f"restriction:{r.id}")
    return correct


def validate_manifest(value):
    if not isinstance(value, dict):
        raise ValueError("Manifest must be an object")
    allowed = {
        "generator",
        "template",
        "protocol",
        "milestone",
        "cpu",
        "memory_mb",
        "pids",
    }
    if set(value) - allowed:
        raise ValueError("Unsupported manifest fields")
    generator, template = value.get("generator"), value.get("template")
    if generator and generator not in GENERATORS:
        raise ValueError("Generator is not registered")
    templates = current_app.extensions["locked"]["templates"]
    if template and template not in templates:
        raise ValueError("Template is not in the approved runner catalog")
    if not generator and not template:
        raise ValueError("Select a generator or instance template")
    if value.get("protocol", "web") not in ("web", "tcp"):
        raise ValueError("Protocol must be web or tcp")
    if template and value.get("protocol", "web") != templates[template]["protocol"]:
        raise ValueError("Protocol does not match the approved template")
    for name, default, lower, upper in (
        ("cpu", 0.5, 0.1, 2),
        ("memory_mb", 256, 64, 2048),
        ("pids", 64, 16, 256),
    ):
        number = value.get(name, default)
        if (
            isinstance(number, bool)
            or not isinstance(number, (int, float))
            or (name != "cpu" and not isinstance(number, int))
            or not lower <= number <= upper
        ):
            raise ValueError(f"Invalid {name}")
    if value.get("milestone") and (
        not isinstance(value["milestone"], str)
        or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", value["milestone"])
    ):
        raise ValueError("Invalid milestone name")
    return value


def detect_solve(team_id, challenge_id, solve_event):
    challenge = LockedChallenge.query.get(challenge_id)
    milestone = (challenge.manifest or {}).get("milestone") if challenge else None
    if milestone:
        proof = Event.query.filter_by(
            team_id=team_id, challenge_id=challenge_id, kind="challenge.milestone"
        ).all()
        if not any(p.details.get("name") == milestone for p in proof):
            incident(
                "missing_milestone",
                team_id,
                challenge_id,
                f"A solve was recorded without the configured milestone '{milestone}'.",
                "Challenge telemetry may be incomplete or modified. Offline work is possible.",
                [solve_event.id],
                confidence="low",
                key=f"milestone:{solve_event.id}",
            )
    cutoff = utcnow() - timedelta(minutes=setting("timing_window_minutes", 30))
    mine = Event.query.filter(
        Event.team_id == team_id,
        Event.kind == "submission.solved",
        Event.created_at >= cutoff,
    ).all()
    peers = Event.query.filter(
        Event.team_id != team_id,
        Event.kind == "submission.solved",
        Event.created_at >= cutoff,
    ).all()
    matches = {}
    gap = setting("timing_gap_seconds", 60)
    for m in mine:
        for p in peers:
            if (
                m.challenge_id == p.challenge_id
                and abs((m.created_at - p.created_at).total_seconds()) <= gap
            ):
                matches.setdefault(p.team_id, {})[m.challenge_id] = [m.id, p.id]
    for peer, challenges in matches.items():
        if len(challenges) >= setting("timing_challenges", 3):
            pair = sorted((team_id, peer))
            incident(
                "correlated_solves",
                team_id,
                challenge_id,
                f"Teams {team_id} and {peer} solved {len(challenges)} shared challenges "
                f"within {gap} seconds of each other in the observation window.",
                "Timing is not proof of collaboration. Difficulty, hints, and event-wide solve bursts can explain this.",
                [x for ids in challenges.values() for x in ids],
                confidence="low",
                key=f"timing:{pair}:{utcnow().strftime('%Y%m%d%H')}",
            )


def public_record(row):
    # This intentionally ignores the viewer's admin privileges: public output is identical for everyone.
    team = Teams.query.get(row.team_id)
    challenge = Challenges.query.get(row.challenge_id) if row.challenge_id else None
    team_visible = bool(
        team
        and not team.hidden
        and get_config("account_visibility") == "public"
        and not re.search(r"CTF\{", team.name, re.IGNORECASE)
    )
    challenge_visible = bool(
        challenge
        and challenge.state == "visible"
        and get_config("challenge_visibility") == "public"
        and not challenge.requirements
        and not re.search(r"CTF\{", challenge.name, re.IGNORECASE)
    )
    return {
        "id": row.id,
        "team": team.name if team_visible else "Team name withheld",
        "team_id": row.team_id if team_visible else None,
        "challenge": challenge.name if challenge_visible else None,
        "category": row.category,
        "rule": row.rule,
        "summary": row.summary,
        "penalty": row.penalty,
        "decided_at": row.decided_at.isoformat() + "Z",
        "appeal_status": row.appeal_status,
    }
