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
