from sqlalchemy import exists
from sqlalchemy.orm import aliased

from CTFd.models import Solves, db
from CTFd.plugins.kn1ghts.models import Stage


def accepted(challenge_id, team_id):
    return exists().where(
        (Solves.challenge_id == challenge_id) & (Solves.team_id == team_id)
    )


def sequentially_eligible(team_id):
    if team_id is None:
        return Stage.ordinal == 1
    prior = aliased(Stage)
    return (
        ~exists()
        .where(
            (prior.revision_id == Stage.revision_id)
            & (prior.ordinal < Stage.ordinal)
            & ~accepted(prior.challenge_id, team_id).correlate(prior)
        )
        .correlate(Stage)
    )


def has_accepted_solve(team_id, challenge_id, *, lock=False):
    query = db.session.query(Solves.id).filter_by(
        team_id=team_id, challenge_id=challenge_id
    )
    if lock:
        query = query.with_for_update(read=True)
    return query.first() is not None


def progress_revision(team_id, *, lock=False):
    if team_id is None:
        return "0"
    query = (
        db.session.query(Solves.id)
        .filter_by(team_id=team_id)
        .order_by(Solves.id.desc())
    )
    if lock:
        query = query.with_for_update(read=True)
    solves = [str(solve_id) for (solve_id,) in query]
    if not solves:
        return "0"
    from CTFd.utils.security.signing import hmac

    return hmac(f"kn1ghts:progress:{team_id}:" + ",".join(solves))


def valid_command_key(value):
    import re

    return (
        isinstance(value, str) and re.fullmatch(r"[a-z0-9_-]{1,80}", value) is not None
    )


def prepare_attempt(team_id, actor_id, challenge_id, key):
    from flask import g

    from CTFd.models import Challenges
    from CTFd.plugins.kn1ghts.models import AttemptCommand

    challenge = (
        Challenges.query.filter_by(id=challenge_id)
        .populate_existing()
        .with_for_update()
        .first_or_404()
    )
    if challenge.state != "visible" or challenge.type not in (
        "standard",
        "dynamic",
        "locked",
    ):
        from flask import abort

        abort(404)
    g.kn1ghts_atomic_attempt = True
    g.kn1ghts_attempt_team = team_id
    if key is not None:
        command = (
            AttemptCommand.query.filter_by(team_id=team_id, command_key=key)
            .with_for_update()
            .first()
        )
        if command is not None:
            if (command.actor_id, command.challenge_id) != (actor_id, challenge_id):
                from CTFd.plugins.kn1ghts.api import failure

                return failure(
                    409, "command_conflict", "Use a new command key for a new attempt."
                )
            g.kn1ghts_attempt_replay = True
            return {"success": True, "data": command.outcome}
        g.kn1ghts_attempt_command = (team_id, key, actor_id, challenge_id)
    if has_accepted_solve(team_id, challenge_id, lock=True):
        return {
            "success": True,
            "data": {"status": "already_solved", "message": "Already solved."},
        }
    return None


def finish_attempt(result):
    from flask import g

    from CTFd.cache import clear_challenges, clear_standings
    from CTFd.plugins.kn1ghts.models import AttemptCommand

    if not getattr(g, "kn1ghts_atomic_attempt", False):
        return result
    payload = result[0] if isinstance(result, tuple) else result
    data = payload.get("data") if isinstance(payload, dict) else None
    if (
        data is not None
        and data.get("status") in ("correct", "incorrect", "partial", "already_solved")
        and not getattr(g, "kn1ghts_attempt_replay", False)
    ):
        team_id = g.kn1ghts_attempt_team
        data["progress_revision"] = progress_revision(team_id, lock=True)
        command = getattr(g, "kn1ghts_attempt_command", None)
        if command:
            team_id, key, actor_id, challenge_id = command
            db.session.add(
                AttemptCommand(
                    team_id=team_id,
                    command_key=key,
                    actor_id=actor_id,
                    challenge_id=challenge_id,
                    outcome=dict(data),
                )
            )
    db.session.commit()
    if (
        data is not None
        and data.get("status") in ("correct", "incorrect", "partial")
        and not getattr(g, "kn1ghts_attempt_replay", False)
    ):
        clear_standings()
        clear_challenges()
    return result
