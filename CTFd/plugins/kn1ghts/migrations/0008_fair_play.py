import sqlalchemy as sa

revision = "kn_0008"
down_revision = "kn_0007"


def upgrade(op):
    op.create_table(
        "kn_fair_play_review",
        sa.Column("decision_id", sa.Integer(), primary_key=True),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("proposer_id", sa.Integer(), nullable=False),
        sa.Column(
            "rule_revision_id", sa.Integer(), sa.ForeignKey("kn_rules_revision.id")
        ),
        sa.Column("reviewer_id", sa.Integer()),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("points", sa.Integer()),
        sa.Column("award_id", sa.Integer(), unique=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("reversal_by", sa.Integer()),
        sa.Column("reversal_reason", sa.Text()),
    )
    op.create_index(
        "ix_kn_fair_play_review_team_id", "kn_fair_play_review", ["team_id"]
    )
    op.create_table(
        "kn_standings_snapshot",
        sa.Column("freeze", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
    )


def downgrade(op):
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM kn_fair_play_review LIMIT 1"))
        .first()
    ):
        raise RuntimeError(
            "Restore a pre-Fair Play backup before downgrading decision history."
        )
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM kn_standings_snapshot LIMIT 1"))
        .first()
    ):
        raise RuntimeError(
            "Restore a pre-Fair Play backup before downgrading standings history."
        )
    op.drop_table("kn_standings_snapshot")
    op.drop_table("kn_fair_play_review")
