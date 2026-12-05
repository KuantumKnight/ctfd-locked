import re

from flask import abort
from sqlalchemy.orm import undefer

from CTFd.models import Challenges, Solves, Users, db
from CTFd.plugins.kn1ghts.author_manifest import manifest_digest, validate_manifest
from CTFd.plugins.kn1ghts.missions import MissionConflict, store_revision
from CTFd.plugins.kn1ghts.models import (
    ActiveStage,
    AuthorAudit,
    AuthorDraft,
    AuthorGrant,
    Mission,
    MissionRevision,
    Stage,
    Wave,
)
from CTFd.plugins.kn1ghts.onboarding import lock_row
from CTFd.plugins.kn1ghts.projections import dossier_content
from CTFd.plugins.kn1ghts.waves import now_utc, publication_stages, revoke_stages


def valid_id(value):
    return type(value) is int and 0 < value <= 2_147_483_647


def audit(actor_id, action, details, draft_id=None):
    db.session.add(
        AuthorAudit(
            draft_id=draft_id, actor_id=actor_id, action=action, details=details
        )
    )


def author_grant(user_id, *, lock=False):
    query = AuthorGrant.query.filter_by(
        user_id=user_id, enabled=True
    ).populate_existing()
    if lock:
        query = query.with_for_update(read=True)
    grant = query.first()
    if grant is None:
        abort(403)
    return grant


def set_grant(actor_id, user_id, enabled, ids, reason):
    if not (type(enabled) is bool and isinstance(ids, list) and len(ids) <= 1000):
        raise ValueError()
    if (
        not all(valid_id(value) for value in ids)
        or len(ids) != len(set(ids))
        or (not enabled and ids)
    ):
        raise ValueError()
    if lock_row(db.session, Users.__table__, user_id) is None:
        abort(404)
    if len(ids) != Challenges.query.filter(Challenges.id.in_(ids)).count():
        raise ValueError()
    grant = AuthorGrant.query.filter_by(user_id=user_id).with_for_update().first()
    if grant is None:
        grant = AuthorGrant(user_id=user_id)
        db.session.add(grant)
    grant.enabled, grant.challenge_ids = enabled, sorted(ids)
    details = {
        "user_id": user_id,
        "enabled": enabled,
        "challenge_ids": grant.challenge_ids,
    }
    audit(actor_id, "grant", {**details, "reason": reason})
    return details


def drafts(actor_id=None):
    query = AuthorDraft.query
    if actor_id is None:
        return query.filter(
            db.or_(AuthorDraft.state != "draft", AuthorDraft.mission_id.is_not(None))
        )
    return query.filter_by(author_id=actor_id)


def get_draft(draft_id, actor_id=None, *, lock=False):
    query = drafts(actor_id).filter_by(id=draft_id)
    if lock:
        if not query.with_entities(AuthorDraft.id).first():
            abort(404)
        lock_row(db.session, AuthorDraft.__table__, draft_id)
        query = (
            query.options(undefer(AuthorDraft.manifest))
            .populate_existing()
            .with_for_update()
        )
    return query.first_or_404()


def create_draft(slug, actor_id):
    if (
        not isinstance(slug, str)
        or len(slug) > 80
        or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
    ):
        raise ValueError()
    draft = AuthorDraft(author_id=actor_id, slug=slug)
    db.session.add(draft)
    db.session.flush()
    audit(actor_id, "create", {"version": draft.version}, draft.id)
    return draft


def check_version(version, actual):
    if not valid_id(version) or version != actual:
        raise MissionConflict()


def record(draft, actor_id, action, **details):
    draft.version += 1
    audit(actor_id, action, {**details, "version": draft.version}, draft.id)


def save(draft, grant, manifest):
    if draft.state == "submitted":
        raise MissionConflict()
    validate_manifest(manifest, grant)
    draft.manifest, draft.state = manifest, "draft"
    record(draft, draft.author_id, "save")


def submit(draft, grant):
    if draft.state != "draft":
        raise MissionConflict()
    validate_manifest(draft.manifest, grant)
    draft.state = "submitted"
    record(draft, draft.author_id, "submit")


def revision_for(mission_id, revision_id):
    return MissionRevision.query.filter_by(
        id=revision_id, mission_id=mission_id
    ).first_or_404()


def previous_publication(mission):
    query = MissionRevision.query.filter_by(mission_id=mission.id)
    if mission.active_revision_no:
        return query.filter_by(revision_no=mission.active_revision_no).first()
    return (
        query.filter(MissionRevision.published_at.is_not(None))
        .order_by(
            MissionRevision.published_at.desc(), MissionRevision.revision_no.desc()
        )
        .first()
    )


def impact(mission, revision):
    previous = previous_publication(mission)
    ids = [
        row.challenge_id
        for row in Stage.query.filter_by(revision_id=revision.id).order_by(
            Stage.ordinal
        )
    ]
    current = (
        [
            row.challenge_id
            for row in Stage.query.filter_by(revision_id=previous.id).order_by(
                Stage.ordinal
            )
        ]
        if previous
        else []
    )
    return {
        "active_revision_id": previous.id
        if previous and mission.active_revision_no
        else None,
        "revision_id": revision.id,
        "accepted_solves": Solves.query.filter(
            Solves.challenge_id.in_(set(current + ids))
        ).count(),
        "stage_order_preserved": not previous or current == ids,
    }


def locked_wave(wave_id, version):
    lock_row(db.session, Wave.__table__, wave_id)
    wave = (
        Wave.query.filter_by(id=wave_id)
        .populate_existing()
        .with_for_update()
        .first_or_404()
    )
    check_version(version, wave.version)
    return wave


def approve(draft, actor_id, wave_id, wave_version, reason):
    if draft.state != "submitted" or actor_id == draft.author_id:
        raise MissionConflict()
    grant = author_grant(draft.author_id, lock=True)
    if Users.query.filter_by(id=draft.author_id, banned=False).first() is None:
        raise MissionConflict()
    title, teaser, sections, ids, assets, scene = validate_manifest(
        draft.manifest, grant
    )
    mission = db.session.get(Mission, draft.mission_id) if draft.mission_id else None
    if mission and mission.wave_id != wave_id:
        raise MissionConflict()
    if wave_id is None:
        wave = Wave()
        db.session.add(wave)
        db.session.flush()
    else:
        wave = locked_wave(wave_id, wave_version)
    if wave.status not in (("draft", "published") if mission else ("draft",)):
        raise MissionConflict()
    if mission is None:
        mission = Mission(
            slug=draft.slug,
            author_user_id=draft.author_id,
            wave_id=wave.id,
            author_managed=True,
        )
        db.session.add(mission)
        db.session.flush()
        draft.mission_id = mission.id
    revision = store_revision(mission, title, teaser, sections, ids, assets, scene)
    revision.manifest_digest = manifest_digest(revision, ids, assets)
    wave.version += 1
    draft.revision_id, draft.state = revision.id, "approved"
    record(
        draft,
        actor_id,
        "approve",
        reason=reason,
        wave_id=wave.id,
        digest=revision.manifest_digest,
        revision_id=revision.id,
        impact=impact(mission, revision),
    )


def edit_publication(draft, actor_id, action, revision_id, wave_version, reason):
    from CTFd.plugins.kn1ghts.config import event_window

    if action != "withdraw" and event_window(lock=True)[0] == "ended":
        raise MissionConflict()
    if not draft.mission_id:
        raise MissionConflict()
    mission = db.session.get(Mission, draft.mission_id)
    wave = locked_wave(mission.wave_id, wave_version)
    if wave.status != "published" or (
        action != "withdraw" and event_window()[0] == "ended"
    ):
        raise MissionConflict()
    mission = (
        Mission.query.filter_by(id=mission.id)
        .populate_existing()
        .with_for_update()
        .one()
    )
    previous = previous_publication(mission)
    if previous is None:
        raise MissionConflict()
    if action == "withdraw":
        if not mission.active_revision_no:
            raise MissionConflict()
        revision = previous
    else:
        revision = revision_for(mission.id, revision_id)
        if (
            (revision.published_at is not None) != (action == "rollback")
            or (action == "activate" and revision.id != draft.revision_id)
            or mission.active_revision_no == revision.revision_no
        ):
            raise MissionConflict()
    affected = impact(mission, revision)
    if not affected["stage_order_preserved"]:
        raise MissionConflict()
    stage_ids = {
        row.challenge_id: row
        for row in ActiveStage.query.join(Stage, Stage.id == ActiveStage.stage_id)
        .filter(ActiveStage.wave_id == wave.id, Stage.revision_id == previous.id)
        .with_for_update()
    }
    if action == "withdraw":
        revoke_stages(wave, list(stage_ids))
        for active in stage_ids.values():
            db.session.delete(active)
        mission.active_revision_no = 0
    else:
        for stage in publication_stages(mission, revision):
            active = stage_ids.get(stage.challenge_id)
            if active is None:
                db.session.add(
                    ActiveStage(
                        challenge_id=stage.challenge_id,
                        stage_id=stage.id,
                        wave_id=wave.id,
                    )
                )
            else:
                active.stage_id = stage.id
        if revision.published_at is None:
            revision.published_at = now_utc()
        mission.active_revision_no = revision.revision_no
    wave.version += 1
    record(draft, actor_id, action, reason=reason, wave_id=wave.id, impact=affected)


def serialize(draft, *, detail=True, operator=False):
    data = {
        "id": draft.id,
        "author_id": draft.author_id,
        "slug": draft.slug,
        "state": draft.state,
        "version": draft.version,
        "mission_id": draft.mission_id,
        "revision_id": draft.revision_id,
    }
    if not detail:
        return data
    data["manifest"] = None if operator and draft.state == "draft" else draft.manifest
    if operator:
        mission = (
            db.session.get(Mission, draft.mission_id) if draft.mission_id else None
        )
        wave = db.session.get(Wave, mission.wave_id) if mission else None
        revisions = (
            MissionRevision.query.filter_by(mission_id=draft.mission_id)
            .order_by(MissionRevision.revision_no)
            .all()
            if mission
            else []
        )
        data.update(
            wave_id=wave.id if wave else None,
            wave_version=wave.version if wave else None,
            active_revision_id=next(
                (
                    row.id
                    for row in revisions
                    if wave.status == "published"
                    and row.revision_no == mission.active_revision_no
                ),
                None,
            ),
            revisions=[
                {
                    "id": row.id,
                    "number": row.revision_no,
                    "digest": row.manifest_digest,
                    "published_at": iso_utc(row.published_at),
                }
                for row in revisions
            ],
            history=[
                {
                    "action": row.action,
                    "actor_id": row.actor_id,
                    "created_at": iso_utc(row.created_at),
                    "details": row.details,
                }
                for row in AuthorAudit.query.filter_by(draft_id=draft.id).order_by(
                    AuthorAudit.id
                )
            ],
        )
    return data


def iso_utc(timestamp):
    return timestamp.isoformat() + "Z" if timestamp else None


def preview(draft, persona):
    if persona == "anonymous":
        return {"persona": persona, "mission": None}
    title, teaser, sections, _, _, scene = validate_manifest(
        draft.manifest, author_grant(draft.author_id)
    )
    if persona == "sealed":
        return {
            "persona": persona,
            "mission": {"slug": draft.slug, "state": "sealed", **teaser}
            if teaser
            else None,
        }
    stages = [{"ordinal": 1, "state": "available"}]
    return {
        "persona": persona,
        "mission": {
            "slug": draft.slug,
            "title": title,
            "state": "released",
            "stages": stages,
            **dossier_content(
                MissionRevision(sections=sections), stages, include_assets=False
            ),
        },
        "scene": scene,
    }
