from datetime import datetime

from sqlalchemy.dialects.mysql import DATETIME

from CTFd.models import Challenges, db


def timestamp_type():
    return db.DateTime().with_variant(DATETIME(fsp=6), "mysql")


def utcnow():
    return datetime.utcnow()


class LockedChallenge(Challenges):
    __tablename__ = "locked_challenges"
    __mapper_args__ = {"polymorphic_identity": "locked"}
    id = db.Column(db.Integer, db.ForeignKey("challenges.id"), primary_key=True)
    revision = db.Column(db.Integer, default=1, nullable=False)
    manifest = db.Column(db.JSON, nullable=False, default=dict)


class Assignment(db.Model):
    __tablename__ = "locked_assignments"
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(
        db.Integer, db.ForeignKey("teams.id"), nullable=False, index=True
    )
    challenge_id = db.Column(db.Integer, db.ForeignKey("challenges.id"), nullable=False)
    revision = db.Column(db.Integer, nullable=False)
    flag_cipher = db.Column(db.Text, nullable=False)
    flag_digest = db.Column(db.String(64), unique=True, nullable=False)
    seed_cipher = db.Column(db.Text, nullable=False)
    created_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    __table_args__ = (db.UniqueConstraint("team_id", "challenge_id", "revision"),)


class Restriction(db.Model):
    __tablename__ = "locked_restrictions"
    team_id = db.Column(db.Integer, db.ForeignKey("teams.id"), primary_key=True)
    until = db.Column(timestamp_type())
    reset_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    reset_event_id = db.Column(db.Integer, default=0, nullable=False)


class Event(db.Model):
    __tablename__ = "locked_events"
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(timestamp_type(), default=utcnow, nullable=False, index=True)
    user_id = db.Column(db.Integer, index=True)
    team_id = db.Column(db.Integer, index=True)
    challenge_id = db.Column(db.Integer, index=True)
    instance_id = db.Column(db.Integer)
    kind = db.Column(db.String(64), nullable=False, index=True)
    source = db.Column(db.String(32), default="platform", nullable=False)
    correlation_id = db.Column(db.String(64), nullable=False)
    details = db.Column(db.JSON, default=dict, nullable=False)
    dedup_key = db.Column(db.String(128), unique=True)


class Incident(db.Model):
    __tablename__ = "locked_incidents"
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(timestamp_type(), default=utcnow, nullable=False, index=True)
    team_id = db.Column(db.Integer, nullable=False, index=True)
    owner_team_id = db.Column(db.Integer)
    challenge_id = db.Column(db.Integer)
    event_id = db.Column(db.Integer, db.ForeignKey("locked_events.id"))
    category = db.Column(db.String(64), nullable=False)
    severity = db.Column(db.String(16), nullable=False)
    confidence = db.Column(db.String(32), nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    alternative = db.Column(db.Text, nullable=False)
    evidence = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(32), default="open", nullable=False)
    notes = db.Column(db.Text, default="", nullable=False)
    dedup_key = db.Column(db.String(128), unique=True)


class Artifact(db.Model):
    __tablename__ = "locked_artifacts"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey("locked_assignments.id"), unique=True, nullable=False
    )
    status = db.Column(db.String(32), default="queued", nullable=False)
    filename = db.Column(db.String(255))
    content_type = db.Column(db.String(128))
    location = db.Column(db.String(255))
    error = db.Column(db.String(255))


class Instance(db.Model):
    __tablename__ = "locked_instances"
    id = db.Column(db.Integer, primary_key=True)
    assignment_id = db.Column(
        db.Integer, db.ForeignKey("locked_assignments.id"), unique=True, nullable=False
    )
    team_id = db.Column(db.Integer, nullable=False, index=True)
    challenge_id = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), default="queued", nullable=False)
    generation = db.Column(db.Integer, default=1, nullable=False)
    expires_at = db.Column(timestamp_type(), nullable=False)
    updated_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    error = db.Column(db.String(255))


class Grant(db.Model):
    __tablename__ = "locked_grants"
    id = db.Column(db.Integer, primary_key=True)
    digest = db.Column(db.String(64), unique=True, nullable=False)
    instance_id = db.Column(
        db.Integer, db.ForeignKey("locked_instances.id"), nullable=False
    )
    generation = db.Column(db.Integer, nullable=False)
    user_id = db.Column(db.Integer, nullable=False)
    team_id = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(16), nullable=False)
    expires_at = db.Column(timestamp_type(), nullable=False)
    used_at = db.Column(timestamp_type())
    revoked = db.Column(db.Boolean, default=False, nullable=False)


class Decision(db.Model):
    __tablename__ = "locked_decisions"
    id = db.Column(db.Integer, primary_key=True)
    incident_id = db.Column(
        db.Integer, db.ForeignKey("locked_incidents.id"), unique=True, nullable=False
    )
    team_id = db.Column(db.Integer, nullable=False)
    challenge_id = db.Column(db.Integer)
    category = db.Column(db.String(64), nullable=False)
    rule = db.Column(db.Text, nullable=False)
    summary = db.Column(db.Text, nullable=False)
    penalty = db.Column(db.Text, nullable=False)
    decided_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    published_at = db.Column(timestamp_type())
    published = db.Column(db.Boolean, default=False, nullable=False)
    overturned = db.Column(db.Boolean, default=False, nullable=False)
    appeal_status = db.Column(db.String(32), default="none", nullable=False)


class Appeal(db.Model):
    __tablename__ = "locked_appeals"
    id = db.Column(db.Integer, primary_key=True)
    decision_id = db.Column(
        db.Integer, db.ForeignKey("locked_decisions.id"), unique=True, nullable=False
    )
    user_id = db.Column(db.Integer, nullable=False)
    statement = db.Column(db.Text, nullable=False)
    created_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    resolution = db.Column(db.Text)


class Job(db.Model):
    __tablename__ = "locked_jobs"
    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(32), nullable=False)
    object_id = db.Column(db.Integer, nullable=False)
    dedup_key = db.Column(db.String(128), unique=True, nullable=False)
    status = db.Column(db.String(32), default="pending", nullable=False, index=True)
    attempts = db.Column(db.Integer, default=0, nullable=False)
    available_at = db.Column(timestamp_type(), default=utcnow, nullable=False)
    claimed_at = db.Column(timestamp_type())
    claim_token = db.Column(db.String(64))
    error = db.Column(db.String(255))


class State(db.Model):
    __tablename__ = "locked_state"
    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.JSON, nullable=False)
