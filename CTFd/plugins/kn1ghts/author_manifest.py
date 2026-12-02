import hashlib
import json
import re
import unicodedata
from html import unescape
from io import BytesIO
from urllib.parse import urlsplit

from PIL import Image

from CTFd.models import Challenges
from CTFd.plugins.kn1ghts.missions import dossier_asset, text


class InvalidManifest(ValueError):
    def __init__(self, path, code, message):
        self.details = [{"path": path, "code": code, "message": message}]


def digest(content):
    return hashlib.sha256(content).hexdigest()


def plain(value, limit, path):
    try:
        value = text(value, limit)
    except ValueError:
        raise InvalidManifest(path, "invalid_text", "Text is missing or too long.")
    decoded = unescape(value)
    if (
        "<" in decoded
        or ">" in decoded
        or any(
            unicodedata.category(char) in ("Cc", "Cf") and char not in "\n\t"
            for char in decoded
        )
        or re.search(r"\b(?:javascript|vbscript|data|file)\s*:", decoded, re.I)
    ):
        raise InvalidManifest(path, "unsafe_text", "Use plain text and safe links.")
    return value


def attribution_url(value, path):
    try:
        if (
            not isinstance(value, str)
            or len(value) > 500
            or not value.isascii()
            or re.search(r"[\\\s<>\x00-\x1f\x7f]", value)
        ):
            raise ValueError()
        url = urlsplit(value)
        if (
            url.scheme != "https"
            or url.username is not None
            or url.password is not None
            or url.port not in (None, 443)
            or not re.fullmatch(
                r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}",
                url.hostname or "",
            )
            or url.hostname.rsplit(".", 1)[-1] in ("local", "internal", "localhost")
        ):
            raise ValueError()
    except ValueError:
        raise InvalidManifest(path, "unsafe_url", "Use a public HTTPS source URL.")
    return value


def validate_asset(entry, section, path):
    base_keys = {"kind", "label", "filename", "media_type", "content_base64"}
    required = base_keys | {"sha256", "source", "license"}
    if (
        not isinstance(entry, dict)
        or not required <= entry.keys()
        or entry.keys() - required - {"source_url"}
    ):
        raise InvalidManifest(
            path, "invalid_asset", "Provide file bytes, digest and rights."
        )
    try:
        asset = dossier_asset({key: entry[key] for key in base_keys}, section)
    except ValueError as error:
        raise InvalidManifest(path, "invalid_asset", str(error))
    if digest(asset.content) != entry["sha256"]:
        raise InvalidManifest(
            path + ".sha256", "digest_mismatch", "Check the upload digest."
        )
    asset.label = plain(entry["label"], 160, path + ".label")
    if asset.kind == "attachment":
        try:
            content = asset.content.decode("utf-8")
        except UnicodeDecodeError:
            content = None
        if not asset.filename.lower().endswith(".txt"):
            raise InvalidManifest(
                path, "invalid_asset", "Attachments must be UTF-8 .txt files."
            )
        plain(content, 512 * 1024, path + ".content_base64")
    else:
        image_format = {
            "image/png": "PNG",
            "image/jpeg": "JPEG",
            "image/webp": "WEBP",
        }[asset.media_type]
        try:
            with Image.open(BytesIO(asset.content), formats=[image_format]) as image:
                if max(image.size) > 2048 or getattr(image, "is_animated", False):
                    raise ValueError()
                cleaned = image.convert("RGB" if image_format == "JPEG" else "RGBA")
                cleaned.info.clear()
                output = BytesIO()
                cleaned.save(output, format=image_format)
                asset.content = output.getvalue()
                if len(asset.content) > 512 * 1024:
                    raise ValueError()
        except (ValueError, OSError, Image.DecompressionBombError):
            raise InvalidManifest(
                path,
                "invalid_asset",
                "Supply a valid still image up to 2048 pixels per side and 512 KiB.",
            )
    asset.manifest_metadata = {
        "sha256": digest(asset.content),
        "bytes": len(asset.content),
        "source": plain(entry["source"], 200, path + ".source"),
        "license": plain(entry["license"], 120, path + ".license"),
    }
    if "source_url" in entry:
        asset.manifest_metadata["source_url"] = attribution_url(
            entry["source_url"], path + ".source_url"
        )
    return asset


def validate_manifest(manifest, grant):
    if not isinstance(manifest, dict) or manifest.keys() - {
        "title",
        "public_teaser",
        "sections",
        "stages",
        "scene",
    }:
        raise InvalidManifest(
            "manifest", "invalid_fields", "Use the documented mission fields."
        )
    title = plain(manifest.get("title"), 160, "title")
    teaser = manifest.get("public_teaser")
    if teaser is not None:
        if not isinstance(teaser, dict) or set(teaser) != {"title", "teaser"}:
            raise InvalidManifest(
                "public_teaser",
                "invalid_teaser",
                "Provide a separate public title and teaser.",
            )
        teaser = {
            "title": plain(teaser["title"], 160, "public_teaser.title"),
            "teaser": plain(teaser["teaser"], 1000, "public_teaser.teaser"),
        }

    stages = manifest.get("stages")
    if not isinstance(stages, list) or not 5 <= len(stages) <= 100:
        raise InvalidManifest(
            "stages", "stage_count", "Provide five to 100 ordered stages."
        )
    allowed = {
        row.id
        for row in Challenges.query.with_entities(Challenges.id).filter(
            Challenges.id.in_(grant.challenge_ids),
            Challenges.type.in_(("standard", "dynamic", "locked")),
        )
    }
    ids = []
    for index, item in enumerate(stages):
        if (
            not isinstance(item, dict)
            or set(item) != {"ordinal", "challenge_id"}
            or type(item["ordinal"]) is not int
            or item["ordinal"] != index + 1
        ):
            raise InvalidManifest(
                f"stages.{index}",
                "invalid_stage",
                "Use consecutive ordinals starting at one.",
            )
        challenge_id = item["challenge_id"]
        if (
            type(challenge_id) is not int
            or challenge_id not in allowed
            or challenge_id in ids
        ):
            raise InvalidManifest(
                f"stages.{index}.challenge_id",
                "invalid_stage",
                "Use a distinct stage from your assigned challenges.",
            )
        ids.append(challenge_id)

    sections = manifest.get("sections")
    if not isinstance(sections, list) or not 1 <= len(sections) <= 30:
        raise InvalidManifest(
            "sections", "section_count", "Provide one to 30 dossier sections."
        )
    cleaned, assets = [], []
    for index, section in enumerate(sections):
        path = f"sections.{index}"
        if not isinstance(section, dict) or section.keys() - {
            "heading",
            "body",
            "release",
            "assets",
        }:
            raise InvalidManifest(
                path, "invalid_section", "Use the documented section fields."
            )
        row = {
            "heading": plain(section.get("heading"), 160, path + ".heading"),
            "body": plain(section.get("body"), 8000, path + ".body"),
        }
        if "release" in section:
            release = section["release"]
            if (
                not isinstance(release, dict)
                or set(release) != {"stage", "state"}
                or type(release["stage"]) is not int
                or not 1 <= release["stage"] <= len(ids)
                or release["state"] not in ("available", "solved")
            ):
                raise InvalidManifest(
                    path + ".release",
                    "invalid_release",
                    "Select a stage and release state.",
                )
            row["release"] = release
        entries = section.get("assets", [])
        if not isinstance(entries, list) or len(assets) + len(entries) > 6:
            raise InvalidManifest(
                path + ".assets", "asset_count", "Use up to six dossier assets."
            )
        assets.extend(
            validate_asset(entry, index + 1, f"{path}.assets.{offset}")
            for offset, entry in enumerate(entries)
        )
        cleaned.append(row)

    scene = manifest.get("scene")
    if scene is not None:
        if (
            not isinstance(scene, dict)
            or set(scene) != {"body", "exit"}
            or scene["exit"] not in ("dossier", "room")
        ):
            raise InvalidManifest(
                "scene",
                "invalid_exit",
                "A scene must explicitly exit to the dossier or room.",
            )
        scene = {
            "body": plain(scene["body"], 4000, "scene.body"),
            "exit": scene["exit"],
        }
    return title, teaser, cleaned, ids, assets, scene


def manifest_digest(revision, challenge_ids, assets):
    value = [
        revision.title,
        revision.public_teaser,
        revision.sections,
        challenge_ids,
        revision.scene,
        sorted(
            [
                asset.id,
                asset.section,
                asset.kind,
                asset.label,
                asset.filename,
                asset.media_type,
                asset.manifest_metadata,
                digest(asset.content),
            ]
            for asset in assets
        ),
    ]
    return digest(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())
