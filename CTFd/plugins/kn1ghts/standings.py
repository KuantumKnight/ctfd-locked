import hashlib
import json
import re
from datetime import datetime, timezone
from types import SimpleNamespace

from flask import current_app
from sqlalchemy.orm import Session

from CTFd.models import Awards, Challenges, Configs, Solves, db
from CTFd.plugins.challenges.decay import DECAY_FUNCTIONS
from CTFd.plugins.kn1ghts.models import FairPlayReview, StandingsSnapshot
from CTFd.plugins.kn1ghts.onboarding import lock_row
from CTFd.plugins.locked import service
from CTFd.utils import get_config
from CTFd.utils.modes import TEAMS_MODE, get_model
from CTFd.utils.scores import query_standings


def now_utc():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(date):
    return date.isoformat() + "Z"


def enabled():
    return current_app.config.get("KN1GHTS_EVENT_ENABLED", False)


def freeze_value():
    value = get_config("freeze")
    return int(value) if value and int(value) > 0 else None


def snapshot(session, freeze):
    return session.get(StandingsSnapshot, freeze) if freeze is not None else None


def dynamic_values(session, cutoff):
    model = get_model()
    challenges = (
        session.query(Challenges)
        .filter(
            db.or_(
                Challenges.type == "dynamic", Challenges.function.in_(DECAY_FUNCTIONS)
            )
        )
        .all()
    )
    counts = dict(
        session.query(Solves.challenge_id, db.func.count(Solves.id))
        .join(model, Solves.account_id == model.id)
        .filter(
            Solves.challenge_id.in_([row.id for row in challenges]),
            Solves.date < cutoff,
            model.hidden.is_(False),
            model.banned.is_(False),
        )
        .group_by(Solves.challenge_id)
    )
    return {
        row.id: DECAY_FUNCTIONS.get(row.function, DECAY_FUNCTIONS["logarithmic"])(
            row, counts.get(row.id, 0)
        )
        for row in challenges
    }


def capture(session, cutoff):
    values = dict(
        session.query(Challenges.id, Challenges.value)
        .join(Solves, Solves.challenge_id == Challenges.id)
        .filter(Solves.date < cutoff)
        .distinct()
    )
    values.update(dynamic_values(session, cutoff))
    awards = session.query(FairPlayReview.award_id).filter(
        FairPlayReview.award_id.is_not(None)
    )
    rows = query_standings(
        session,
        cutoff=cutoff,
        score_values=values,
        include_ties=True,
        exclude_awards=awards,
    )
    return (
        [[row.account_id, int(row.score), iso(row.tie_at), row.tie_id] for row in rows],
        {str(challenge_id): value for challenge_id, value in values.items()},
    )


def ensure_snapshot(freeze):
    cutoff = datetime.utcfromtimestamp(freeze)
    with Session(db.engine) as writer, writer.begin():
        # Serialize initial capture and official publication on the native freeze setting.
        setting_id = writer.query(Configs.id).filter_by(key="freeze").scalar()
        if setting_id is None:
            return None
        lock_row(writer, Configs.__table__, setting_id)
        setting = (
            writer.query(Configs.value)
            .filter_by(id=setting_id)
            .with_for_update()
            .scalar()
        )
        if not setting or int(setting) != freeze:
            return None
        row = (
            writer.query(StandingsSnapshot)
            .filter_by(freeze=freeze)
            .with_for_update()
            .first()
        )
        if row is None:
            rows, values = capture(writer, cutoff)
            row = StandingsSnapshot(
                freeze=freeze,
                captured_at=cutoff,
                state="frozen",
                version=1,
                rows=rows,
                values=values,
            )
            writer.add(row)
        writer.flush()
        writer.expunge(row)
        return row


def current_snapshot():
    if enabled():
        from CTFd.plugins.kn1ghts.config import event_window
        from CTFd.plugins.kn1ghts.jobs import FINAL_STANDINGS_KEY

        _, _, closure = event_window()
        if closure.closed_at is not None:
            return snapshot(db.session, FINAL_STANDINGS_KEY)
    freeze = freeze_value()
    if freeze is None or now_utc() < datetime.utcfromtimestamp(freeze):
        return None
    row = snapshot(db.session, freeze)
    return row if row is not None else ensure_snapshot(freeze)


def sanctions(session):
    return (
        {
            team_id
            for (team_id,) in session.query(FairPlayReview.team_id).filter_by(
                kind="disqualify", active=True
            )
        }
        if get_config("user_mode") == TEAMS_MODE
        else set()
    )


def frozen_rows(row, disqualified):
    model = get_model()
    scores = {
        account_id: (score, date, tie_id)
        for account_id, score, date, tie_id in row.rows
    }
    if get_config("user_mode") == TEAMS_MODE:
        for award in Awards.query.join(
            FairPlayReview, FairPlayReview.award_id == Awards.id
        ).filter(FairPlayReview.active.is_(True)):
            score, date, tie_id = scores.get(award.team_id, (0, "", 0))
            scores[award.team_id] = (
                score + award.value,
                max(date, iso(award.date)),
                max(tie_id, award.id),
            )
    visible = db.session.query(
        model.id, model.name, model.oauth_id, model.bracket_id
    ).filter(
        model.id.in_(set(scores) - disqualified),
        model.hidden.is_(False),
        model.banned.is_(False),
    )
    from CTFd.models import Brackets

    ranked = visible.add_columns(Brackets.name.label("bracket_name")).outerjoin(
        Brackets, Brackets.id == model.bracket_id
    )
    ordered = sorted(
        ranked, key=lambda team: (-scores[team.id][0], *scores[team.id][1:], team.id)
    )
    return [
        SimpleNamespace(
            account_id=team.id,
            name=team.name,
            oauth_id=team.oauth_id,
            bracket_id=team.bracket_id,
            bracket_name=team.bracket_name,
            score=scores[team.id][0],
        )
        for team in ordered
    ]


def standings_view(*, staff=False):
    row = current_snapshot()
    frozen = row is not None and row.state in ("frozen", "final")
    disqualified = sanctions(db.session)
    if frozen and not staff:
        rows = frozen_rows(row, disqualified)
    else:
        rows = query_standings(db.session, admin=staff)
        if not staff:
            rows = [
                account for account in rows if account.account_id not in disqualified
            ]
    state = row.state if row else "live"
    if enabled():
        from CTFd.plugins.kn1ghts.config import event_window

        phase, _, closure = event_window()
        if phase == "ended" and closure.closed_at is None:
            state = "closing"
    return rows, {
        "snapshot_at": iso(row.captured_at) if frozen and not staff else iso(now_utc()),
        "frozen": frozen and not staff,
        "state": state,
        "version": row.version if row else None,
    }


def publish_standings(action, version, reason, actor_id):
    from CTFd.cache import clear_standings
    from CTFd.plugins.kn1ghts.config import event_window

    if event_window(lock=True)[0] == "ended":
        return None
    row = current_snapshot()
    if row is None:
        return None
    if db.engine.dialect.name == "sqlite":
        StandingsSnapshot.query.filter_by(freeze=row.freeze).update(
            {StandingsSnapshot.version: StandingsSnapshot.version},
            synchronize_session=False,
        )
    locked = (
        StandingsSnapshot.query.filter_by(freeze=row.freeze)
        .populate_existing()
        .with_for_update()
        .one()
    )
    if (
        locked.version != version
        or locked.state == "final"
        or (action == "unfreeze" and locked.state != "frozen")
    ):
        return None
    previous = locked.state
    if action == "finalize":
        locked.captured_at = now_utc()
        locked.rows, locked.values = capture(db.session, locked.captured_at)
    locked.state = "released" if action == "unfreeze" else "final"
    locked.version += 1
    service.event(
        "standings." + action,
        user_id=actor_id,
        details={
            "previous": previous,
            "version": locked.version,
            "reason": reason,
            "snapshot_at": iso(locked.captured_at),
        },
    )
    db.session.commit()
    clear_standings()
    return {"state": locked.state, "version": locked.version}


def paginate(items, limit, cursor):
    if (
        not isinstance(limit, str)
        or not re.fullmatch(r"[0-9]{1,2}", limit)
        or not 1 <= int(limit) <= 50
    ):
        raise ValueError()
    revision = hashlib.sha256(
        json.dumps(items, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    offset = 0
    if cursor is not None:
        if not re.fullmatch(r"[0-9a-f]{24}\.[1-9][0-9]{0,8}", cursor):
            raise ValueError()
        expected, offset = cursor.split(".")
        if expected != revision:
            raise LookupError()
        offset = int(offset)
    end = offset + int(limit)
    return {
        "items": items[offset:end],
        "next_cursor": f"{revision}.{end}" if end < len(items) else None,
    }
