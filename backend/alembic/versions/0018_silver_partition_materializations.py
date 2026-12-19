"""Track Silver materialization state by source partition."""

import sqlalchemy as sa

from alembic import op

revision = "0018_silver_partition_state"
down_revision = "0017_durable_partition_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "silver_partition_materializations",
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("partition_key", sa.String(length=32), nullable=False),
        sa.Column("source_run_id", sa.String(length=36), nullable=False),
        sa.Column("source_row_count", sa.BigInteger(), nullable=False),
        sa.Column("output_row_count", sa.BigInteger(), nullable=False),
        sa.Column("transformation_version", sa.String(length=40), nullable=False),
        sa.Column("materialized_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_row_count >= 0 AND output_row_count >= 0",
            name="ck_silver_partition_materializations_counts",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["datasets.report_id"],
            name="fk_silver_partition_materializations_dataset",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_partition_materializations_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "report_id",
            "partition_key",
            name="pk_silver_partition_materializations",
        ),
    )
    op.create_index(
        "ix_silver_partition_materializations_source_run_id",
        "silver_partition_materializations",
        ["source_run_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_silver_partition_materializations_source_run_id",
        table_name="silver_partition_materializations",
    )
    op.drop_table("silver_partition_materializations")
