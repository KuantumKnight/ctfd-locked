from flask import url_for

from CTFd.models import Teams, Users
from CTFd.plugins.kn1ghts.onboarding import TEAM_LIMIT
from CTFd.utils.config.visibility import accounts_visible, scores_visible
from CTFd.utils.scores import get_standings


def own_team(user):
    team = Teams.query.with_entities(Teams.name).filter_by(id=user.team_id).one()
    members = (
        Users.query.with_entities(Users.id, Users.name, Users.hidden)
        .filter_by(team_id=user.team_id, banned=False)
        .order_by(Users.id)
        .limit(TEAM_LIMIT)
    )
    profiles_visible = accounts_visible() and scores_visible()
    return {
        "name": team.name,
        "members": [
            {
                "slot": slot,
                "name": member.name,
                "link": url_for("users.public", user_id=member.id)
                if profiles_visible and not member.hidden
                else None,
            }
            for slot, member in enumerate(members, 1)
        ],
    }


def directory_page(user, cursor, limit):
    rows = (
        Teams.query.with_entities(Teams.id, Teams.name)
        .filter(
            Teams.id > cursor,
            Teams.id != user.team_id,
            Teams.hidden.is_(False),
            Teams.banned.is_(False),
        )
        .order_by(Teams.id)
        .limit(limit + 1)
        .all()
    )
    ranks = {
        row.account_id: (rank, int(row.score))
        for rank, row in enumerate(get_standings(admin=False), 1)
    }
    return {
        "items": [
            {"name": row.name, "rank": rank, "score": score}
            for row in rows[:limit]
            for rank, score in (ranks.get(row.id, (None, 0)),)
        ],
        "next_cursor": str(rows[limit - 1].id) if len(rows) > limit else None,
    }
