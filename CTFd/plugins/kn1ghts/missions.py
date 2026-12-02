import base64
import binascii
import re
from html import unescape
from uuid import uuid4

import nh3

from CTFd.models import Challenges, Users, db
from CTFd.plugins.kn1ghts.models import (
    DossierAsset,
    Mission,
    MissionRevision,
    Stage,
    Wave,
)
from CTFd.plugins.kn1ghts.onboarding import lock_row

DOSSIER_MEDIA_TYPES = {
    "illustration": {"image/png", "image/jpeg", "image/webp"},
    "attachment": {"application/octet-stream"},
}


class MissionConflict(ValueError):
    pass


def text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid mission text.")
    return value.strip()


def dossier_text(value):
    cleaned = nh3.clean(value, tags=set(), clean_content_tags={"script", "style"})
    return unescape(cleaned).translate({ord("<"): None, ord(">"): None}).strip()


def dossier_asset(entry, section):
    if not isinstance(entry, dict) or set(entry) != {
        "kind",
        "label",
        "filename",
        "media_type",
        "content_base64",
    }:
        raise ValueError("Invalid dossier asset.")
    filename = entry["filename"]
    encoded = entry["content_base64"]
    if (
        not isinstance(filename, str)
        or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,99}", filename)
        or not isinstance(encoded, str)
        or len(encoded) > 700_000
    ):
        raise ValueError("Invalid dossier asset name or size.")
    try:
        content = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("Dossier assets must contain base64 file bytes.")
    if not 0 < len(content) <= 512 * 1024:
        raise ValueError("Dossier assets must be at most 512 KiB.")
    kind, media_type = entry["kind"], entry["media_type"]
    if (
        not isinstance(kind, str)
        or not isinstance(media_type, str)
        or media_type not in DOSSIER_MEDIA_TYPES.get(kind, ())
    ):
        raise ValueError("Invalid dossier asset type.")
    if kind == "illustration":
        if not (
            (media_type == "image/png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
            or (media_type == "image/jpeg" and content.startswith(b"\xff\xd8\xff"))
            or (
                media_type == "image/webp"
                and content[:4] == b"RIFF"
                and content[8:12] == b"WEBP"
            )
        ):
            raise ValueError("Illustrations must be PNG, JPEG or WebP.")
    return DossierAsset(
        id=uuid4().hex,
        section=section,
        kind=kind,
        label=text(dossier_text(text(entry["label"], 160)), 160),
        filename=filename,
        media_type=media_type,
        content=content,
    )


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
    cleaned, assets = [], []
    for index, section in enumerate(sections, 1):
        if (
            not isinstance(section, dict)
            or not {"heading", "body"} <= section.keys()
            or section.keys() - {"heading", "body", "release", "assets"}
        ):
            raise ValueError("Invalid dossier section fields.")
        payload = {
            field: text(dossier_text(text(section[field], limit)), limit)
            for field, limit in (("heading", 160), ("body", 8000))
        }
        if "release" in section:
            release = section["release"]
            if (
                not isinstance(release, dict)
                or set(release) != {"stage", "state"}
                or type(release["stage"]) is not int
                or not 1 <= release["stage"] <= len(challenge_ids)
                or release["state"] not in ("available", "solved")
            ):
                raise ValueError("Invalid dossier section release predicate.")
            payload["release"] = release
        entries = section.get("assets", [])
        if not isinstance(entries, list) or len(assets) + len(entries) > 6:
            raise ValueError("A dossier can contain up to six assets.")
        assets.extend(dossier_asset(entry, index) for entry in entries)
        cleaned.append(payload)
    return text(data.get("title"), 160), teaser, cleaned, challenge_ids, assets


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
        if mission.author_managed:
            raise MissionConflict()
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
    title, teaser, sections, challenge_ids, assets = validated_revision(data)
    if mission is None:
        mission = Mission(
            slug=slug,
            author_user_id=author_id,
            wave_id=wave.id,
            designated_completion=designated,
        )
        db.session.add(mission)
        db.session.flush()
    revision = store_revision(mission, title, teaser, sections, challenge_ids, assets)
    wave.version += 1
    return mission, revision, wave


def store_revision(mission, title, teaser, sections, challenge_ids, assets, scene=None):
    previous = (
        MissionRevision.query.filter_by(mission_id=mission.id)
        .order_by(MissionRevision.revision_no.desc())
        .with_for_update()
        .first()
    )
    revision = MissionRevision(
        mission_id=mission.id,
        revision_no=previous.revision_no + 1 if previous else 1,
        title=title,
        public_teaser=teaser,
        sections=sections,
        scene=scene,
    )
    db.session.add(revision)
    db.session.flush()
    db.session.add_all(
        Stage(revision_id=revision.id, ordinal=ordinal, challenge_id=challenge_id)
        for ordinal, challenge_id in enumerate(challenge_ids, 1)
    )
    for asset in assets:
        asset.revision_id = revision.id
    db.session.add_all(assets)
    return revision
