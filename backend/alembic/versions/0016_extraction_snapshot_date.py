from alembic import op
import sqlalchemy as sa

revision = "0016_extraction_snapshot_date"
down_revision = "0015_merge_padronizacao"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "extraction_runs",
        sa.Column("snapshot_date", sa.Date(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("extraction_runs", "snapshot_date")
