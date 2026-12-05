from datetime import datetime

from sqlalchemy.dialects.mysql import DATETIME, MEDIUMBLOB

from CTFd.models import db


class UserState(db.Model):
    __tablename__ = "kn_user_state"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    intro_state = db.Column(db.String(20), nullable=False, default="not_started")
    checkpoint = db.Column(db.Integer, nullable=False, default=0)
    mode = db.Column(db.String(12), nullable=False, default="immersive")
    outro_state = db.Column(db.String(20), nullable=False, default="not_started")
    outro_checkpoint = db.Column(db.Integer, nullable=False, default=0)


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
    author_managed = db.Column(db.Boolean, nullable=False, default=False)
    active_revision_no = db.Column(db.Integer)
    designated_completion = db.Column(db.Boolean, nullable=False, default=False)


class MissionRevision(db.Model):
    __tablename__ = "kn_mission_revision"

    id = db.Column(db.Integer, primary_key=True)
    mission_id = db.Column(db.Integer, db.ForeignKey("kn_mission.id"), nullable=False)
    revision_no = db.Column(db.Integer, nullable=False)
    title = db.Column(db.String(160), nullable=False)
    public_teaser = db.Column(db.JSON)
    sections = db.Column(db.JSON, nullable=False)
    scene = db.Column(db.JSON)
    manifest_digest = db.Column(db.String(64))
    published_at = db.Column(db.DateTime)
    __table_args__ = (db.UniqueConstraint("mission_id", "revision_no"),)


class DossierAsset(db.Model):
    __tablename__ = "kn_dossier_asset"

    id = db.Column(db.String(32), primary_key=True)
    revision_id = db.Column(
        db.Integer, db.ForeignKey("kn_mission_revision.id"), nullable=False, index=True
    )
    section = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(12), nullable=False)
    label = db.Column(db.String(160), nullable=False)
    filename = db.Column(db.String(100), nullable=False)
    media_type = db.Column(db.String(32), nullable=False)
    manifest_metadata = db.Column(db.JSON)
    content = db.deferred(
        db.Column(db.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False)
    )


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


class ActiveStage(db.Model):
    __tablename__ = "kn_active_stage"

    challenge_id = db.Column(
        db.Integer, db.ForeignKey("challenges.id"), primary_key=True
    )
    stage_id = db.Column(
        db.Integer, db.ForeignKey("kn_stage.id"), nullable=False, unique=True
    )
    wave_id = db.Column(
        db.Integer, db.ForeignKey("kn_wave.id"), nullable=False, index=True
    )


class WaveCommand(db.Model):
    __tablename__ = "kn_wave_command"

    wave_id = db.Column(db.Integer, db.ForeignKey("kn_wave.id"), primary_key=True)
    command_key = db.Column(db.String(80), primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(12), nullable=False)
    expected_version = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.String(500), nullable=False)
    due_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    outcome = db.Column(db.JSON, nullable=False)


class WavePublication(db.Model):
    __tablename__ = "kn_wave_outbox"

    wave_id = db.Column(db.Integer, db.ForeignKey("kn_wave.id"), primary_key=True)
    version = db.Column(db.Integer, primary_key=True)
    due_at = db.Column(db.DateTime, nullable=False)
    retry_at = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pending")
    failures = db.Column(db.Integer, nullable=False, default=0)
    __table_args__ = (db.Index("ix_kn_wave_outbox_due", "status", "retry_at"),)


class AttemptCommand(db.Model):
    __tablename__ = "kn_attempt_command"

    team_id = db.Column(
        db.Integer, db.ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True
    )
    command_key = db.Column(db.String(80), primary_key=True)
    actor_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    challenge_id = db.Column(
        db.Integer, db.ForeignKey("challenges.id", ondelete="CASCADE"), nullable=False
    )
    outcome = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class Announcement(db.Model):
    __tablename__ = "kn_announcement"

    id = db.Column(db.Integer, primary_key=True)


class AnnouncementRevision(db.Model):
    __tablename__ = "kn_announcement_revision"

    id = db.Column(db.Integer, primary_key=True)
    announcement_id = db.Column(
        db.Integer, db.ForeignKey("kn_announcement.id"), nullable=False
    )
    revision = db.Column(db.Integer, nullable=False)
    actor_id = db.Column(db.Integer, nullable=False)
    command_key = db.Column(db.String(80), nullable=False)
    request_digest = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)
    published_at = db.Column(db.DateTime, nullable=False, index=True)
    expires_at = db.Column(db.DateTime)
    audience = db.Column(db.String(4), nullable=False)
    team_id = db.Column(db.Integer, db.ForeignKey("teams.id", ondelete="SET NULL"))
    severity = db.Column(db.String(10), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    link = db.Column(db.String(120))
    __table_args__ = (
        db.UniqueConstraint("announcement_id", "revision"),
        db.UniqueConstraint("actor_id", "command_key"),
    )


class AnnouncementRead(db.Model):
    __tablename__ = "kn_announcement_read"

    revision_id = db.Column(
        db.Integer, db.ForeignKey("kn_announcement_revision.id"), primary_key=True
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    read_at = db.Column(db.DateTime, nullable=False)


class AuthorGrant(db.Model):
    __tablename__ = "kn_author_grant"

    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    enabled = db.Column(db.Boolean, nullable=False)
    challenge_ids = db.Column(db.JSON, nullable=False)


class AuthorDraft(db.Model):
    __tablename__ = "kn_author_draft"

    id = db.Column(db.Integer, primary_key=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    slug = db.Column(db.String(80), nullable=False)
    mission_id = db.Column(db.Integer, db.ForeignKey("kn_mission.id"), unique=True)
    revision_id = db.Column(db.Integer, db.ForeignKey("kn_mission_revision.id"))
    manifest = db.deferred(db.Column(db.JSON))
    state = db.Column(db.String(12), nullable=False, default="draft")
    version = db.Column(db.Integer, nullable=False, default=1)
    __table_args__ = (db.UniqueConstraint("author_id", "slug"),)


class AuthorAudit(db.Model):
    __tablename__ = "kn_author_audit"

    id = db.Column(db.Integer, primary_key=True)
    draft_id = db.Column(db.Integer, db.ForeignKey("kn_author_draft.id"), index=True)
    actor_id = db.Column(db.Integer, nullable=False)
    action = db.Column(db.String(16), nullable=False)
    details = db.Column(db.JSON, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class FairPlayReview(db.Model):
    __tablename__ = "kn_fair_play_review"

    decision_id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, nullable=False, index=True)
    proposer_id = db.Column(db.Integer, nullable=False)
    rule_revision_id = db.Column(db.Integer, db.ForeignKey("kn_rules_revision.id"))
    reviewer_id = db.Column(db.Integer)
    kind = db.Column(db.String(12), nullable=False)
    points = db.Column(db.Integer)
    award_id = db.Column(db.Integer, unique=True)
    active = db.Column(db.Boolean, nullable=False, default=False)
    reversal_by = db.Column(db.Integer)
    reversal_reason = db.Column(db.Text)


class StandingsSnapshot(db.Model):
    __tablename__ = "kn_standings_snapshot"

    freeze = db.Column(db.BigInteger, primary_key=True, autoincrement=False)
    captured_at = db.Column(db.DateTime, nullable=False)
    state = db.Column(db.String(8), nullable=False)
    version = db.Column(db.Integer, nullable=False)
    rows = db.Column(db.JSON, nullable=False)
    values = db.Column(db.JSON, nullable=False)


class CompletionPolicy(db.Model):
    __tablename__ = "kn_completion_policy"

    id = db.Column(db.Integer, primary_key=True)
    version = db.Column(db.Integer, nullable=False)
    requirement_set = db.Column(db.JSON, nullable=False)
    final_release = db.Column(db.Boolean, nullable=False)
    scene = db.Column(db.JSON)


class EventClosure(db.Model):
    __tablename__ = "kn_event_closure"

    id = db.Column(db.Integer, primary_key=True)
    cutoff = db.Column(db.DateTime().with_variant(DATETIME(fsp=6), "mysql"))
    closed_at = db.Column(db.DateTime().with_variant(DATETIME(fsp=6), "mysql"))
