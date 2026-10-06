"""Initial Locked schema. Plugin tables are additive to upstream CTFd."""
revision = "locked_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade(op):
    from CTFd.plugins.locked import models

    for table in models.db.metadata.sorted_tables:
        if table.name.startswith("locked_"):
            table.create(bind=op.get_bind(), checkfirst=True)


def downgrade(op):
    from CTFd.plugins.locked import models

    for table in reversed(models.db.metadata.sorted_tables):
        if table.name.startswith("locked_"):
            table.drop(bind=op.get_bind(), checkfirst=True)
