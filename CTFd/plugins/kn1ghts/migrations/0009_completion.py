import sqlalchemy as sa

revision = "kn_0009"
down_revision = "kn_0008"


def upgrade(op):
    op.add_column(
        "kn_user_state",
        sa.Column(
            "outro_state", sa.String(20), nullable=False, server_default="not_started"
        ),
    )
    op.add_column(
        "kn_user_state",
        sa.Column("outro_checkpoint", sa.Integer(), nullable=False, server_default="0"),
    )
    policy = op.create_table(
        "kn_completion_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("requirement_set", sa.JSON(), nullable=False),
        sa.Column("final_release", sa.Boolean(), nullable=False),
        sa.Column("scene", sa.JSON()),
    )
    op.bulk_insert(
        policy, [{"id": 1, "version": 0, "requirement_set": [], "final_release": False}]
    )


def downgrade(op):
    connection = op.get_bind()
    for query in (
        "SELECT 1 FROM kn_completion_policy WHERE version != 0",
        "SELECT 1 FROM kn_user_state WHERE outro_state != 'not_started' LIMIT 1",
    ):
        if connection.execute(sa.text(query)).first():
            raise RuntimeError(
                "Restore a pre-completion backup to roll back completion history."
            )
    op.drop_table("kn_completion_policy")
    with op.batch_alter_table("kn_user_state") as batch:
        batch.drop_column("outro_checkpoint")
        batch.drop_column("outro_state")
