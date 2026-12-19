from alembic import op
import sqlalchemy as sa

revision = "0007_monthly_partition_frequency"
down_revision = "0006_sales_targets_report_558"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "datasets",
        sa.Column(
            "partition_frequency",
            sa.String(length=12),
            nullable=False,
            server_default="day",
        ),
    )
    op.execute(
        sa.text(
            "UPDATE datasets SET partition_frequency = 'month' WHERE report_id = 558"
        )
    )


def downgrade() -> None:
    op.drop_column("datasets", "partition_frequency")
