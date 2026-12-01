import re

from CTFd.models import Challenges, Users, db
from CTFd.plugins.kn1ghts.models import Mission, MissionRevision, Stage, Wave
from CTFd.plugins.kn1ghts.onboarding import lock_row


class MissionConflict(ValueError):
    pass


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid mission text.")
    return value.strip()


def validated_revision(data):
    stage_items = data.get("stages")
    if not isinstance(stage_items, list) or not 5 <= len(stage_items) <= 100:
        raise ValueError("A mission requires five to 100 stages.")
    challenge_ids = []
    for ordinal, entry in enumerate(stage_items, 1):
        if (
            not isinstance(entry, dict)
            or entry.get("ordinal") != ordinal
            or type(entry.get("ordinal")) is not int
            or type(entry.get("challenge_id")) is not int
        ):
            raise ValueError("Stages must have consecutive ordinals and challenge IDs.")
        challenge_ids.append(entry["challenge_id"])
    existing = (
        Challenges.query.with_entities(Challenges.id)
        .filter(Challenges.id.in_(challenge_ids))
        .count()
    )
    if existing != len(challenge_ids):
        raise ValueError("Stage challenges must exist and be distinct.")

    teaser = data.get("public_teaser")
    if teaser is not None:
        if not isinstance(teaser, dict) or set(teaser) != {"title", "teaser"}:
            raise ValueError("A public teaser requires a separate title and teaser.")
        teaser = {
            "title": text(teaser["title"], 160),
            "teaser": text(teaser["teaser"], 1000),
        }

    sections = data.get("sections", [])
    if not isinstance(sections, list) or len(sections) > 30:
        raise ValueError("Invalid dossier sections.")
    cleaned = []
    for section in sections:
        if not isinstance(section, dict) or set(section) != {"heading", "body"}:
            raise ValueError("Sections require a heading and plain-text body.")
        cleaned.append(
            {
                "heading": text(section["heading"], 160),
                "body": text(section["body"], 8000),
            }
        )
    return text(data.get("title"), 160), teaser, cleaned, challenge_ids


def latest_revision(mission_id):
    return (
        MissionRevision.query.filter_by(mission_id=mission_id)
        .order_by(MissionRevision.revision_no.desc())
        .first()
    )


def save_draft(data, actor_id, mission_id=None):
    if mission_id is None:
        slug = data.get("slug")
        author_id = data.get("author_user_id", actor_id)
        wave_id = data.get("wave_id")
        designated = data.get("designated_completion", False)
        if (
            not isinstance(slug, str)
            or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
            or len(slug) > 80
            or type(author_id) is not int
            or (wave_id is not None and type(wave_id) is not int)
            or type(designated) is not bool
        ):
            raise ValueError("Invalid mission identity.")
        author = Users.query.filter_by(id=author_id, banned=False).first()
        if author is None:
            raise ValueError("Author must be an active account.")
        mission = None
    else:
        mission = db.session.get(Mission, mission_id)
        if mission is None:
            raise LookupError()
        wave_id = mission.wave_id
    if wave_id is None:
        wave = Wave()
        db.session.add(wave)
        db.session.flush()
    else:
        lock_row(db.session, Wave.__table__, wave_id)
        wave = Wave.query.filter_by(id=wave_id).with_for_update().first()
        if wave is None:
            raise LookupError()
    if wave.status != "draft" or (
        mission is not None
        and (
            type(data.get("expected_version")) is not int
            or data["expected_version"] != wave.version
        )
    ):
        raise MissionConflict()
    title, teaser, sections, challenge_ids = validated_revision(data)
    if mission is None:
        mission = Mission(
            slug=slug,
            author_user_id=author_id,
            wave_id=wave.id,
            designated_completion=designated,
        )
        db.session.add(mission)
        db.session.flush()
        number = 1
    else:
        number = latest_revision(mission.id).revision_no + 1
    revision = MissionRevision(
        mission_id=mission.id,
        revision_no=number,
        title=title,
        public_teaser=teaser,
        sections=sections,
    )
    db.session.add(revision)
    db.session.flush()
    db.session.add_all(
        Stage(revision_id=revision.id, ordinal=ordinal, challenge_id=challenge_id)
        for ordinal, challenge_id in enumerate(challenge_ids, 1)
    )
    wave.version += 1
    return mission, revision, wave
