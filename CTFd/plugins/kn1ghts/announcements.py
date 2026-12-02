"""Immutable staff publications and participant-scoped inbox queries."""

import hashlib
import json
import re
from datetime import datetime, timezone

from flask import url_for
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import aliased

from CTFd.models import Teams, Users, db
from CTFd.plugins.kn1ghts.missions import dossier_text, text
from CTFd.plugins.kn1ghts.models import (
    Announcement,
    AnnouncementRead,
    AnnouncementRevision,
    Mission,
)
from CTFd.plugins.kn1ghts.onboarding import lock_row
from CTFd.plugins.kn1ghts.policy import participant_denial
from CTFd.plugins.kn1ghts.projections import mission_rows, stages_by_mission
from CTFd.plugins.locked import service
from CTFd.utils.config.visibility import accounts_visible, challenges_visible


class PublicationConflict(Exception):
    pass


def clock():
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def parse_time(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("Use a timestamp with an explicit UTC offset.")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.utcoffset() is not None:
            utc_stamp = stamp.astimezone(timezone.utc)
            if utc_stamp.year >= 1000:
                return utc_stamp.replace(tzinfo=None, microsecond=0)
    except (ValueError, OverflowError):
        pass
    raise ValueError("Use a timestamp with an explicit UTC offset.")


def publication_result(row):
    now = clock()
    if row.published_at > now:
        state = "scheduled"
    elif row.expires_at is not None and row.expires_at <= now:
        state = "expired"
    else:
        state = "published"
    return {
        "id": row.announcement_id,
        "revision": row.revision,
        "published_at": row.published_at.isoformat() + "Z",
        "expires_at": row.expires_at.isoformat() + "Z" if row.expires_at else None,
        "state": state,
    }


def find_replay(data, actor_id):
    key = data.get("command_key")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
        raise ValueError("An announcement command key is required.")
    digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    row = AnnouncementRevision.query.filter_by(
        actor_id=actor_id, command_key=key
    ).first()
    if row and row.request_digest != digest:
        raise PublicationConflict()
    return row, digest


def submit_publication(data, actor_id):
    previous, digest = find_replay(data, actor_id)
    if previous:
        return previous
    if set(data) - {
        "announcement_id",
        "expected_revision",
        "command_key",
        "title",
        "body",
        "audience",
        "team_id",
        "severity",
        "published_at",
        "expires_at",
        "link",
    }:
        raise ValueError("Unknown announcement field.")

    audience, team_id = data.get("audience"), data.get("team_id")
    if audience == "team":
        if (
            type(team_id) is not int
            or not 1 <= team_id <= 2147483647
            or not Teams.query.filter_by(id=team_id, banned=False).first()
        ):
            raise ValueError("Select an active team.")
    elif audience != "all" or team_id is not None:
        raise ValueError("Select all participants or one team.")

    severity = data.get("severity")
    if severity not in ("info", "warning", "critical"):
        raise ValueError("Select a supported announcement severity.")
    title = text(dossier_text(text(data.get("title"), 160)), 160)
    body = text(dossier_text(text(data.get("body"), 8000)), 8000)
    link = data.get("link")
    if link is not None and (
        not isinstance(link, str)
        or (
            link not in ("/challenges", "/teams")
            and not re.fullmatch(r"/kn1ghts/#missions/[a-z0-9]+(?:-[a-z0-9]+)*", link)
        )
        or len(link) > 100
    ):
        raise ValueError("Use an approved local announcement link.")

    now = clock()
    published = parse_time(data["published_at"]) if "published_at" in data else now
    expires = (
        parse_time(data["expires_at"]) if data.get("expires_at") is not None else None
    )
    if expires is not None and expires <= max(published, now):
        raise ValueError("Expiration must follow publication and the current time.")
    announcement_id, expected = data.get("announcement_id"), data.get(
        "expected_revision"
    )
    number = 1
    if announcement_id is None and expected is None:
        announcement = Announcement()
        db.session.add(announcement)
        db.session.flush()
        announcement_id = announcement.id
    else:
        if (
            type(announcement_id) is not int
            or type(expected) is not int
            or not 1 <= announcement_id <= 2147483647
            or not 1 <= expected < 2147483647
        ):
            raise ValueError("Select an announcement and expected revision.")
        if lock_row(db.session, Announcement.__table__, announcement_id) is None:
            raise LookupError()
        last = (
            AnnouncementRevision.query.filter_by(announcement_id=announcement_id)
            .order_by(AnnouncementRevision.revision.desc())
            .with_for_update(read=True)
            .first()
        )
        if last is None or expected != last.revision:
            raise PublicationConflict()
        number = last.revision + 1

    row = AnnouncementRevision(
        announcement_id=announcement_id,
        revision=number,
        actor_id=actor_id,
        command_key=data["command_key"],
        request_digest=digest,
        created_at=now,
        published_at=published,
        expires_at=expires,
        audience=audience,
        team_id=team_id,
        severity=severity,
        title=title,
        body=body,
        link=link,
    )
    db.session.add(row)
    service.event(
        "announcement.published",
        team_id=team_id,
        user_id=actor_id,
        details={
            "announcement_id": announcement_id,
            "revision": number,
            "effective_at": published.isoformat() + "Z",
        },
    )
    return row


def eligible(user, now):
    newer = aliased(AnnouncementRevision)
    return AnnouncementRevision.query.filter(
        AnnouncementRevision.published_at <= now,
        db.or_(
            AnnouncementRevision.expires_at.is_(None),
            AnnouncementRevision.expires_at > now,
        ),
        db.or_(
            AnnouncementRevision.audience == "all",
            db.and_(
                AnnouncementRevision.audience == "team",
                AnnouncementRevision.team_id == user.team_id,
            ),
        ),
        ~db.session.query(newer.id)
        .filter(
            newer.announcement_id == AnnouncementRevision.announcement_id,
            newer.revision > AnnouncementRevision.revision,
            newer.published_at <= now,
        )
        .exists(),
    )


def unread_count(user, now):
    return (
        eligible(user, now)
        .filter(
            ~AnnouncementRead.query.filter_by(user_id=user.id)
            .filter(AnnouncementRead.revision_id == AnnouncementRevision.id)
            .exists()
        )
        .count()
    )


def visible_link(link, stages):
    if link == "/challenges" and challenges_visible():
        return url_for("challenges.listing")
    if link == "/teams" and accounts_visible():
        return url_for("teams.listing")
    if link and link.startswith("/kn1ghts/#missions/"):
        slug = link.rsplit("/", 1)[1]
        if slug in stages:
            return url_for("kn1ghts.index", _anchor="missions/" + slug)
    return None


def inbox(user, cursor, limit):
    now = clock()
    query = eligible(user, now)
    if cursor:
        query = query.filter(AnnouncementRevision.id < cursor)
    rows = (
        query.outerjoin(
            AnnouncementRead,
            (AnnouncementRead.revision_id == AnnouncementRevision.id)
            & (AnnouncementRead.user_id == user.id),
        )
        .add_columns(AnnouncementRead.revision_id)
        .order_by(AnnouncementRevision.id.desc())
        .limit(limit + 1)
        .all()
    )
    stages = set()
    if any(row.link and row.link.startswith("/kn1ghts/") for row, _ in rows[:limit]):
        available = stages_by_mission()
        slugs = [
            row.link.rsplit("/", 1)[1]
            for row, _ in rows[:limit]
            if row.link and row.link.startswith("/kn1ghts/")
        ]
        stages = {
            mission.slug
            for mission, revision, _ in mission_rows().filter(Mission.slug.in_(slugs))
            if mission.id in available and available[mission.id][0] == revision.id
        }
    return {
        "items": [
            {
                "id": row.announcement_id,
                "revision": row.revision,
                "title": row.title,
                "body": row.body,
                "severity": row.severity,
                "published_at": row.published_at.isoformat() + "Z",
                "expires_at": row.expires_at.isoformat() + "Z"
                if row.expires_at
                else None,
                "read": read is not None,
                **({"link": link} if (link := visible_link(row.link, stages)) else {}),
            }
            for row, read in rows[:limit]
        ],
        "unread_count": unread_count(user, now),
        "next_cursor": str(rows[limit - 1][0].id) if len(rows) > limit else None,
    }


def mark_read(user, announcement_id, revision):
    if lock_row(db.session, Announcement.__table__, announcement_id) is None:
        raise LookupError()
    original_team_id = user.team_id
    team = (
        Teams.query.filter_by(id=original_team_id)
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
    if team is None or participant_denial(user, team, lock=True):
        raise LookupError()
    now = clock()
    row = (
        AnnouncementRevision.query.filter_by(announcement_id=announcement_id)
        .filter(AnnouncementRevision.published_at <= now)
        .order_by(AnnouncementRevision.revision.desc())
        .with_for_update(read=True)
        .first()
    )
    if (
        row is None
        or row.revision != revision
        or (
            row.audience != "all"
            and (row.audience != "team" or row.team_id != user.team_id)
        )
        or (row.expires_at is not None and row.expires_at <= now)
    ):
        raise LookupError()
    identity = {"revision_id": row.id, "user_id": user.id}
    if db.engine.dialect.name in ("mysql", "mariadb"):
        insert = mysql_insert(AnnouncementRead).values(**identity, read_at=now)
        db.session.execute(
            insert.on_duplicate_key_update(read_at=AnnouncementRead.read_at)
        )
    elif AnnouncementRead.query.filter_by(**identity).first() is None:
        db.session.add(AnnouncementRead(**identity, read_at=now))
    db.session.commit()
    return unread_count(user, clock())
