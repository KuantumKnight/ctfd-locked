from datetime import datetime, timezone

from flask import current_app

from CTFd.models import Challenges, Solves, Users, db
from CTFd.plugins.kn1ghts.author_manifest import plain
from CTFd.plugins.kn1ghts.authors import valid_id
from CTFd.plugins.kn1ghts.config import event_window
from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    CompletionPolicy,
    Mission,
    MissionRevision,
    Stage,
    Wave,
)
from CTFd.plugins.kn1ghts.onboarding import lock_row
from CTFd.plugins.kn1ghts.policy import participant_denial
from CTFd.plugins.locked import service

OUTRO_CHECKPOINTS = 2


def get_policy(*, lock=False, write=False):
    query = CompletionPolicy.query.filter_by(id=1).populate_existing()
    if write and db.engine.dialect.name == "sqlite":
        lock_row(db.session, CompletionPolicy.__table__, 1)
    if lock or write:
        query = query.with_for_update(read=not write)
    return query.one()


def configure_completion(actor_id, data):
    version = data.get("expected_version")
    missions = data.get("missions")
    gate = data.get("final_release")
    if (
        type(version) is not int
        or version < 0
        or type(gate) is not bool
        or not isinstance(missions, list)
        or len(missions) > 1000
        or (gate and not missions)
    ):
        raise ValueError()
    requirements = {}
    for item in missions:
        if not isinstance(item, dict) or set(item) != {"mission_id", "revision"}:
            raise ValueError()
        mission_id, revision = item["mission_id"], item["revision"]
        if (
            not valid_id(mission_id)
            or not valid_id(revision)
            or mission_id in requirements
        ):
            raise ValueError()
        requirements[mission_id] = revision
    known = MissionRevision.query.filter(
        MissionRevision.mission_id.in_(requirements)
    ).with_entities(MissionRevision.mission_id, MissionRevision.revision_no)
    if not set(requirements.items()).issubset(set(known)):
        raise ValueError()
    reason = plain(data.get("reason"), 500, "reason")
    scene = data.get("scene")
    if scene is not None:
        if (
            not isinstance(scene, dict)
            or set(scene) != {"body", "exit"}
            or scene["exit"] != "standings"
        ):
            raise ValueError()
        scene = {"body": plain(scene["body"], 4000, "scene.body"), "exit": "standings"}
    if event_window(lock=True)[0] == "ended":
        return None
    policy = get_policy(write=True)
    if policy.version != version or event_window()[0] == "ended":
        return None
    previous = configuration_data(policy)
    policy.version += 1
    policy.requirement_set = missions
    policy.final_release = gate
    policy.scene = scene
    current = configuration_data(policy)
    service.event(
        "completion.policy",
        user_id=actor_id,
        details={
            "reason": reason,
            "previous": previous,
            "current": current,
        },
    )
    db.session.commit()
    return current


def configuration_data(policy):
    return {
        "version": policy.version,
        "missions": policy.requirement_set,
        "final_release": policy.final_release,
        "scene": policy.scene,
    }


def completion_rows(policy):
    ids = [row["mission_id"] for row in policy.requirement_set]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return (
        db.session.query(
            Mission.id,
            Mission.slug,
            MissionRevision.id.label("revision_id"),
            MissionRevision.revision_no,
            MissionRevision.title,
            Stage.challenge_id,
        )
        .select_from(Mission)
        .join(Wave, Mission.wave_id == Wave.id)
        .join(ActiveStage, ActiveStage.wave_id == Wave.id)
        .join(Stage, Stage.id == ActiveStage.stage_id)
        .join(MissionRevision, MissionRevision.id == Stage.revision_id)
        .join(Challenges, Challenges.id == Stage.challenge_id)
        .filter(
            MissionRevision.mission_id == Mission.id,
            Mission.id.in_(ids),
            Wave.status == "published",
            Wave.published_at <= now,
            db.or_(Wave.due_at.is_(None), Wave.published_at >= Wave.due_at),
            MissionRevision.published_at.is_not(None),
            db.or_(
                Mission.active_revision_no == MissionRevision.revision_no,
                db.and_(
                    Mission.active_revision_no.is_(None),
                    MissionRevision.published_at == Wave.published_at,
                ),
            ),
            ActiveStage.challenge_id == Stage.challenge_id,
            Challenges.state == "visible",
        )
    )


def project(policy, team_id, state, *, lock=False):
    from CTFd.plugins.kn1ghts.policy import START_AT

    phase, cutoff, _ = event_window(start=START_AT)
    rows = completion_rows(policy)
    if phase == "upcoming" and not current_app.config.get("KN1GHTS_LOCAL_PREVIEW"):
        rows = rows.filter(db.false())
    if lock:
        rows = rows.with_for_update(read=True)
    required = {row["mission_id"]: row["revision"] for row in policy.requirement_set}
    present = {}
    for row in rows:
        if required[row.id] == row.revision_no:
            present.setdefault(row.id, []).append(row)
    challenge_ids = [row.challenge_id for stages in present.values() for row in stages]
    solves = Solves.query.with_entities(Solves.challenge_id).filter(
        Solves.team_id == team_id, Solves.challenge_id.in_(challenge_ids)
    )
    if cutoff is not None:
        solves = solves.filter(Solves.date < cutoff.replace(tzinfo=None))
    if lock:
        solves = solves.with_for_update(read=True)
    solved = {challenge_id for (challenge_id,) in solves}
    counts = dict(
        db.session.query(Stage.revision_id, db.func.count(Stage.id))
        .filter(
            Stage.revision_id.in_(
                [stages[0].revision_id for stages in present.values()]
            )
        )
        .group_by(Stage.revision_id)
    )
    completed = []
    for requirement in policy.requirement_set:
        stages = present.get(requirement["mission_id"])
        if not stages:
            continue
        first = stages[0]
        if (
            len(stages) >= 5
            and counts.get(first.revision_id) == len(stages)
            and all(row.challenge_id in solved for row in stages)
        ):
            completed.append(
                {
                    "slug": first.slug,
                    "title": first.title,
                    "revision": first.revision_no,
                }
            )
    eligible = bool(
        policy.final_release and required and len(completed) == len(required)
    )
    outro_state = state.outro_state if state else "not_started"
    resume = eligible and outro_state in ("not_started", "in_progress")
    return {
        "eligible": eligible,
        "policy_version": policy.version,
        "completed_count": len(completed),
        "completed_missions": completed,
        "outro_state": outro_state,
        "checkpoint": state.outro_checkpoint if state else 0,
        "checkpoint_limit": OUTRO_CHECKPOINTS,
        "resume_outro": resume,
        "scene": policy.scene if resume else None,
    }


def lock_completion_view(user):
    policy = get_policy(lock=True)
    ids = [row["mission_id"] for row in policy.requirement_set]
    # A wave must stay stable until the team and viewer are locked.
    waves = Wave.query.join(Mission, Mission.wave_id == Wave.id).filter(
        Mission.id.in_(ids)
    )
    waves.with_entities(Wave.id).order_by(Wave.id).with_for_update(read=True).all()
    team = service.lock_team(user.team_id)
    user = Users.query.filter_by(id=user.id).populate_existing().with_for_update().one()
    return policy, user, team, participant_denial(user, team, lock=True)


def advance_outro(state, action, checkpoint):
    if state.outro_state in ("completed", "skipped"):
        return True
    if action == "skip":
        state.outro_state = "skipped"
    elif action == "complete" and state.outro_checkpoint == OUTRO_CHECKPOINTS:
        state.outro_state = "completed"
    elif action == "checkpoint" and checkpoint == state.outro_checkpoint:
        return True
    elif action == "checkpoint" and checkpoint == state.outro_checkpoint + 1:
        state.outro_checkpoint, state.outro_state = checkpoint, "in_progress"
    else:
        return False
    return True
