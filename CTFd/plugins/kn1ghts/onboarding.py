import click
from flask import current_app, has_app_context
from flask.cli import with_appcontext
from sqlalchemy import event, inspect, select
from sqlalchemy.orm import Session
from werkzeug.exceptions import Forbidden

from CTFd.models import Teams, Users, db
from CTFd.plugins.kn1ghts.models import RulesAck, RulesRevision, UserState

TEAM_LIMIT = 3


def lock_row(session, table, row_id):
    row = table.c.id == row_id
    if db.engine.dialect.name == "sqlite":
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


def active_rules(lock=False):
    query = RulesRevision.query.order_by(RulesRevision.id.desc())
    if lock:
        query = query.with_for_update(read=True)
    return query.first()


def rules_accepted(user_id, lock=False):
    revision = active_rules(lock=lock)
    if revision is None:
        return False
    query = RulesAck.query.filter_by(user_id=user_id, rules_revision_id=revision.id)
    if lock:
        query = query.with_for_update(read=True)
    return query.first() is not None


def user_state(user_id, lock=False):
    if lock:
        lock_row(db.session, Users.__table__, user_id)
    query = UserState.query.filter_by(user_id=user_id)
    row = query.with_for_update().first() if lock else query.first()
    if row is None and lock:
        row = UserState(
            user_id=user_id, mode="immersive", intro_state="not_started", checkpoint=0
        )
        db.session.add(row)
    return row


@click.command("kn1ghts-publish-rules")
@click.argument("rules_file", type=click.File("r", encoding="utf-8"))
@with_appcontext
def publish_rules(rules_file):
    """Publish a new immutable revision from a UTF-8 plain-text file."""
    body = rules_file.read(16001).strip()
    if not body or len(body) > 16000 or "\x00" in body:
        raise click.ClickException("Rules must contain 1–16000 plain-text characters.")
    revision = RulesRevision(body=body)
    db.session.add(revision)
    db.session.commit()
    click.echo(f"Published rules revision {revision.id}")
