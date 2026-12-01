from datetime import datetime

from CTFd.models import db


class UserState(db.Model):
    __tablename__ = "kn_user_state"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    intro_state = db.Column(db.String(20), nullable=False, default="not_started")
    checkpoint = db.Column(db.Integer, nullable=False, default=0)
    mode = db.Column(db.String(12), nullable=False, default="immersive")


class RulesRevision(db.Model):
    __tablename__ = "kn_rules_revision"

    id = db.Column(db.Integer, primary_key=True)
    body = db.Column(db.Text, nullable=False)


class RulesAck(db.Model):
    __tablename__ = "kn_rules_ack"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    rules_revision_id = db.Column(
        db.Integer, db.ForeignKey("kn_rules_revision.id"), primary_key=True
    )
    accepted_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Wave(db.Model):
    __tablename__ = "kn_wave"

    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(12), nullable=False, default="draft")
    version = db.Column(db.Integer, nullable=False, default=1)
    due_at = db.Column(db.DateTime)
    scheduled_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    published_at = db.Column(db.DateTime)
    withdrawn_at = db.Column(db.DateTime)
    __table_args__ = (db.Index("ix_kn_wave_schedule", "status", "due_at"),)


class Mission(db.Model):
    __tablename__ = "kn_mission"

    id = db.Column(db.Integer, primary_key=True)
    wave_id = db.Column(db.Integer, db.ForeignKey("kn_wave.id"), nullable=False)
    author_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    slug = db.Column(db.String(80), nullable=False, unique=True)
    designated_completion = db.Column(db.Boolean, nullable=False, default=False)


class MissionRevision(db.Model):
    __tablename__ = "kn_mission_revision"

    id = db.Column(db.Integer, primary_key=True)
    mission_id = db.Column(db.Integer, db.ForeignKey("kn_mission.id"), nullable=False)
    revision_no = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(160), nullable=False)
    public_teaser = db.Column(db.JSON)
    sections = db.Column(db.JSON, nullable=False)
    published_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint("mission_id", "revision_no"),)


class Stage(db.Model):
    __tablename__ = "kn_stage"

    id = db.Column(db.Integer, primary_key=True)
    revision_id = db.Column(
        db.Integer, db.ForeignKey("kn_mission_revision.id"), nullable=False
    )
    ordinal = db.Column(db.Integer, nullable=False)
    challenge_id = db.Column(db.Integer, db.ForeignKey("challenges.id"), nullable=False)
    __table_args__ = (
        db.UniqueConstraint("revision_id", "ordinal"),
        db.UniqueConstraint("revision_id", "challenge_id"),
        db.CheckConstraint("ordinal > 0"),
    )
