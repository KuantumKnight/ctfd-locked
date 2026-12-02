import sqlalchemy as sa

revision = "kn_0007"
down_revision = "kn_0006"


def upgrade(op):
    op.add_column(
        "kn_mission",
        sa.Column(
            "author_managed", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column("kn_mission", sa.Column("active_revision_no", sa.Integer()))
    op.add_column("kn_mission_revision", sa.Column("scene", sa.JSON()))
    op.add_column("kn_mission_revision", sa.Column("manifest_digest", sa.String(64)))
    op.add_column("kn_dossier_asset", sa.Column("manifest_metadata", sa.JSON()))
    op.create_table(
        "kn_author_grant",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("challenge_ids", sa.JSON(), nullable=False),
    )
    op.create_table(
        "kn_author_draft",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column(
            "mission_id", sa.Integer(), sa.ForeignKey("kn_mission.id"), unique=True
        ),
        sa.Column("revision_id", sa.Integer(), sa.ForeignKey("kn_mission_revision.id")),
        sa.Column("manifest", sa.JSON()),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.UniqueConstraint("author_id", "slug"),
    )
    op.create_table(
        "kn_author_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("draft_id", sa.Integer(), sa.ForeignKey("kn_author_draft.id")),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_kn_author_audit_draft_id", "kn_author_audit", ["draft_id"])


def downgrade(op):
    # Preserve legacy publication selection only when no author-managed mission exists.
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM kn_mission WHERE author_managed LIMIT 1"))
        .first()
    ):
        raise RuntimeError("Restore a pre-authoring backup before downgrading.")
    for table in ("kn_author_audit", "kn_author_draft", "kn_author_grant"):
        op.drop_table(table)
    with op.batch_alter_table("kn_dossier_asset") as batch:
        batch.drop_column("manifest_metadata")
    with op.batch_alter_table("kn_mission_revision") as batch:
        batch.drop_column("scene")
        batch.drop_column("manifest_digest")
    with op.batch_alter_table("kn_mission") as batch:
        batch.drop_column("active_revision_no")
        batch.drop_column("author_managed")
