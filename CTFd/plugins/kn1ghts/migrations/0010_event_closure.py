import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

revision = "kn_0010"
down_revision = "kn_0009"


def upgrade(op):
    closure = op.create_table(
        "kn_event_closure",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cutoff", sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")),
        sa.Column("closed_at", sa.DateTime().with_variant(DATETIME(fsp=6), "mysql")),
    )
    op.bulk_insert(closure, [{"id": 1}])


def downgrade(op):
    if (
        op.get_bind()
        .execute(sa.text("SELECT 1 FROM kn_event_closure WHERE closed_at IS NOT NULL"))
        .first()
    ):
        raise RuntimeError(
            "Restore a pre-closure backup or keep the event closed on this version."
        )
    op.drop_table("kn_event_closure")
