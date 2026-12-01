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
