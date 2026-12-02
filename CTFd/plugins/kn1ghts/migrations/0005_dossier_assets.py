import sqlalchemy as sa
from sqlalchemy.dialects.mysql import MEDIUMBLOB

revision = "kn_0005"
down_revision = "kn_0004"


def upgrade(op):
    op.create_table(
        "kn_dossier_asset",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "revision_id",
            sa.Integer(),
            sa.ForeignKey("kn_mission_revision.id"),
            nullable=False,
        ),
        sa.Column("section", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("label", sa.String(160), nullable=False),
        sa.Column("filename", sa.String(100), nullable=False),
        sa.Column("media_type", sa.String(32), nullable=False),
        sa.Column(
            "content",
            sa.LargeBinary().with_variant(MEDIUMBLOB(), "mysql"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_kn_dossier_asset_revision_id", "kn_dossier_asset", ["revision_id"]
    )


def downgrade(op):
    op.drop_table("kn_dossier_asset")
