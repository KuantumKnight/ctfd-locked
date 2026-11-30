import sqlalchemy as sa

revision = "kn_0001"
down_revision = None


def upgrade(op):
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("kn_user_state"):
        op.create_table(
            "kn_user_state",
            sa.Column(
                "user_id",
                sa.Integer,
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("intro_state", sa.String(20), nullable=False),
            sa.Column("checkpoint", sa.Integer, nullable=False),
            sa.Column("mode", sa.String(12), nullable=False),
        )
    if not inspector.has_table("kn_rules_revision"):
        op.create_table(
            "kn_rules_revision",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("body", sa.Text, nullable=False),
        )
    if not inspector.has_table("kn_rules_ack"):
        op.create_table(
            "kn_rules_ack",
            sa.Column(
                "user_id",
                sa.Integer,
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "rules_revision_id",
                sa.Integer,
                sa.ForeignKey("kn_rules_revision.id"),
                primary_key=True,
            ),
            sa.Column("accepted_at", sa.DateTime, nullable=False),
        )


def downgrade(op):
    op.drop_table("kn_rules_ack")
    op.drop_table("kn_rules_revision")
    op.drop_table("kn_user_state")
