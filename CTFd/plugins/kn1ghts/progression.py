from flask import g, has_request_context
from sqlalchemy import event, exists
from sqlalchemy.orm import Session, aliased

from CTFd.models import Solves, Submissions, db
from CTFd.plugins.kn1ghts.models import Stage


class AttemptOutsideWindow(Exception):
    def __init__(self, denial):
        self.denial = denial


@event.listens_for(Session, "before_flush")
def stamp_event_submissions(session, context, instances):
    if not has_request_context() or not getattr(g, "kn1ghts_atomic_attempt", False):
        return
    submissions = [row for row in session.new if isinstance(row, Submissions)]
    if not submissions:
        return
    from CTFd.plugins.kn1ghts.config import event_window, now_utc

    now = now_utc()
    phase, _, _ = event_window(now)
    if phase == "ended":
        raise AttemptOutsideWindow((403, "event_closed", "The competition has ended."))
    accepted_at = now.replace(tzinfo=None, microsecond=(now.microsecond // 1000) * 1000)
    for row in submissions:
        row.date = accepted_at
    g.kn1ghts_submission_written = True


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
    from CTFd.cache import clear_challenges, clear_standings
    from CTFd.plugins.kn1ghts.config import event_window
    from CTFd.plugins.kn1ghts.models import AttemptCommand

    if not getattr(g, "kn1ghts_atomic_attempt", False):
        return result
    if (
        not getattr(g, "kn1ghts_submission_written", False)
        and not getattr(g, "kn1ghts_attempt_replay", False)
        and event_window()[0] == "ended"
    ):
        raise AttemptOutsideWindow((403, "event_closed", "The competition has ended."))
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
