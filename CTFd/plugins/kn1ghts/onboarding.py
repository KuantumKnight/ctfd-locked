from flask import current_app, has_app_context
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session
from werkzeug.exceptions import Forbidden

from CTFd.models import Teams, Users

TEAM_LIMIT = 3


def lock_row(session, table, row_id):
    row = table.c.id == row_id
    if session.get_bind().dialect.name == "sqlite":
        session.execute(table.update().where(row).values(id=table.c.id))
    return session.execute(select(table.c.id).where(row).with_for_update()).scalar()


@event.listens_for(Session, "before_flush")
def enforce_membership_cap(session, context, instances):
    if not has_app_context() or not current_app.config.get("KN1GHTS_EVENT_ENABLED"):
        return

    joining = {}
    for user in session.new.union(session.dirty):
        if not isinstance(user, Users) or not user.team_id or user.banned:
            continue
        attrs = inspect(user).attrs
        if user in session.new or (
            attrs.team_id.history.has_changes() or attrs.banned.history.has_changes()
        ):
            joining.setdefault(user.team_id, []).append(user)

    for team_id, members in sorted(joining.items()):
        lock_row(session, Teams.__table__, team_id)
        # A locking read sees commits made after the request's first query.
        active = set(
            session.execute(
                select(Users.id)
                .where(Users.team_id == team_id, Users.banned.is_(False))
                .with_for_update()
            ).scalars()
        )
        occupied = len(active) + sum(user.id not in active for user in members)
        if occupied > TEAM_LIMIT:
            raise Forbidden("Teams are limited to three active members.")
