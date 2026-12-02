import sqlalchemy as sa

revision = "kn_0006"
down_revision = "kn_0005"


def upgrade(op):
    op.create_table("kn_announcement", sa.Column("id", sa.Integer(), primary_key=True))
    op.create_table(
        "kn_announcement_revision",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "announcement_id",
            sa.Integer(),
            sa.ForeignKey("kn_announcement.id"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("command_key", sa.String(80), nullable=False),
        sa.Column("request_digest", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("audience", sa.String(4), nullable=False),
        sa.Column(
            "team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="SET NULL")
        ),
        sa.Column("severity", sa.String(10), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(120)),
        sa.UniqueConstraint("announcement_id", "revision"),
        sa.UniqueConstraint("actor_id", "command_key"),
    )
    op.create_index(
        "ix_kn_announcement_revision_published_at",
        "kn_announcement_revision",
        ["published_at"],
    )
    op.create_table(
        "kn_announcement_read",
        sa.Column(
            "revision_id",
            sa.Integer(),
            sa.ForeignKey("kn_announcement_revision.id"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("read_at", sa.DateTime(), nullable=False),
    )


def downgrade(op):
    op.drop_table("kn_announcement_read")
    op.drop_table("kn_announcement_revision")
    op.drop_table("kn_announcement")
