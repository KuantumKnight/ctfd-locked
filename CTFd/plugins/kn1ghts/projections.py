from flask import Blueprint, abort, make_response, render_template, url_for
from jinja2 import TemplateNotFound

from CTFd.models import Challenges, db
from CTFd.plugins.kn1ghts.missions import DOSSIER_MEDIA_TYPES, dossier_text
from CTFd.plugins.kn1ghts.models import ActiveStage, DossierAsset, Stage
from CTFd.plugins.kn1ghts.progression import accepted
from CTFd.utils.decorators import admins_only
from CTFd.utils.user import get_current_user

shell = Blueprint(
    "kn1ghts",
    __name__,
    url_prefix="/kn1ghts",
    template_folder="templates",
    static_folder="static",
)


@shell.get("/")
def index():
    try:
        user = get_current_user()
        response = make_response(
            render_template(
                "kn1ghts/shell.html",
                kn1ghts_onboarding=user is not None and user.type != "admin",
            )
        )
    except TemplateNotFound as error:
        if error.name == "kn1ghts/shell.html":
            abort(404)
        raise
    response.cache_control.no_store = True
    return response


@shell.get("/admin")
@admins_only
def staff_console():
    try:
        response = make_response(render_template("kn1ghts/admin.html"))
    except TemplateNotFound as error:
        if error.name == "kn1ghts/admin.html":
            abort(404)
        raise
    response.cache_control.no_store = True
    return response


def mission_projection(mission, revision, wave, visible_stages):
    if wave.status == "withdrawn":
        return None
    if mission.id in visible_stages:
        if visible_stages[mission.id][0] != revision.id:
            return None
        return {"slug": mission.slug, "title": revision.title, "state": "released"}
    if revision.public_teaser is not None:
        return {
            "slug": mission.slug,
            "state": "sealed",
            "title": revision.public_teaser["title"],
            "teaser": revision.public_teaser["teaser"],
        }
    return None


def mission_rows():
    from CTFd.plugins.kn1ghts.models import Mission, MissionRevision, Wave

    latest = (
        db.session.query(
            MissionRevision.mission_id,
            db.func.max(MissionRevision.revision_no).label("number"),
        )
        .group_by(MissionRevision.mission_id)
        .subquery()
    )
    return (
        db.session.query(Mission, MissionRevision, Wave)
        .join(latest, latest.c.mission_id == Mission.id)
        .join(
            MissionRevision,
            (MissionRevision.mission_id == Mission.id)
            & (
                MissionRevision.revision_no
                == db.func.coalesce(Mission.active_revision_no, latest.c.number)
            ),
        )
        .join(Wave, Wave.id == Mission.wave_id)
        .filter(
            Wave.status.in_(("draft", "scheduled", "published")),
            db.or_(Mission.author_managed.is_(False), Wave.status != "draft"),
        )
    )


def stages_by_mission(*, synthetic=False, mission_id=None):
    from CTFd.plugins.kn1ghts.models import Mission, MissionRevision
    from CTFd.plugins.kn1ghts.policy import (
        active_stages,
        mission_content_open,
        prerequisites_met,
    )

    if not mission_content_open():
        return {}
    user = None if synthetic else get_current_user()
    team_id = user.team_id if user else None
    projections = {}
    rows = active_stages(team_id)
    if mission_id is not None:
        rows = rows.filter(Mission.id == mission_id)
    rows = rows.with_entities(
        Mission.id,
        ActiveStage.challenge_id,
        MissionRevision.id,
        Challenges.requirements,
        Stage.ordinal,
        accepted(Stage.challenge_id, team_id),
    ).order_by(Stage.ordinal)
    for mission_id, challenge_id, revision_id, requirements, ordinal, solved in rows:
        if not prerequisites_met(requirements, user):
            continue
        _, stages = projections.setdefault(mission_id, (revision_id, []))
        stages.append(
            {
                "ordinal": ordinal,
                "state": "solved" if solved else "available",
                "challenge_ref": challenge_id,
            }
        )
    return projections


def visible_sections(revision, stages):
    if not isinstance(revision.sections, list):
        return
    by_ordinal = {stage["ordinal"]: stage["state"] for stage in stages}
    for index, section in enumerate(revision.sections, 1):
        if (
            not isinstance(section, dict)
            or set(section) not in ({"heading", "body"}, {"heading", "body", "release"})
            or not all(isinstance(section[key], str) for key in ("heading", "body"))
        ):
            continue
        if "release" in section:
            release = section["release"]
            if (
                not isinstance(release, dict)
                or set(release) != {"stage", "state"}
                or type(release["stage"]) is not int
                or release["state"] not in ("available", "solved")
            ):
                continue
            state = by_ordinal.get(release["stage"])
            if state != "solved" and (
                state != "available" or release["state"] != state
            ):
                continue
        yield index, section


def dossier_content(revision, stages, *, include_assets):
    visible = dict(visible_sections(revision, stages))
    sections = {
        index: {
            "id": display_id,
            "heading": dossier_text(section["heading"]),
            "body": dossier_text(section["body"]),
            "asset_ids": [],
        }
        for display_id, (index, section) in enumerate(visible.items(), 1)
    }
    assets = []
    if include_assets and visible:
        for asset in DossierAsset.query.filter(
            DossierAsset.revision_id == revision.id, DossierAsset.section.in_(visible)
        ).order_by(DossierAsset.section, DossierAsset.id):
            if asset.media_type not in DOSSIER_MEDIA_TYPES.get(asset.kind, ()):
                continue
            sections[asset.section]["asset_ids"].append(asset.id)
            assets.append(
                {
                    "id": asset.id,
                    "kind": asset.kind,
                    "label": dossier_text(asset.label),
                    "url": url_for("kn1ghts_api.dossier_asset", asset_id=asset.id),
                }
            )
    projection = {"sections": list(sections.values())}
    if assets:
        projection["assets"] = assets
    return projection
