from alembic import op
import sqlalchemy as sa


revision = "0010_partition_comparisons"
down_revision = "0009_sales_order_silver"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "dataset_partitions",
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
    )
    op.create_table(
        "extraction_partition_comparisons",
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("partition_key", sa.String(length=32), nullable=False),
        sa.Column("report_id", sa.Integer(), nullable=False),
        sa.Column("previous_source_run_id", sa.String(length=36), nullable=True),
        sa.Column("change_status", sa.String(length=20), nullable=False),
        sa.Column("previous_row_count", sa.BigInteger(), nullable=True),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("previous_source_bytes", sa.BigInteger(), nullable=True),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False),
        sa.Column("previous_artifact_bytes", sa.BigInteger(), nullable=True),
        sa.Column("artifact_bytes", sa.BigInteger(), nullable=False),
        sa.Column("previous_sha256", sa.String(length=64), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("compared_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["previous_source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_partition_comparisons_previous_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["datasets.report_id"],
            name="fk_partition_comparisons_report",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["extraction_runs.run_id"],
            name="fk_partition_comparisons_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "run_id",
            "partition_key",
            name="pk_extraction_partition_comparisons",
        ),
    )
    op.create_index(
        "ix_extraction_partition_comparisons_run_status",
        "extraction_partition_comparisons",
        ["run_id", "change_status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_extraction_partition_comparisons_run_status",
        table_name="extraction_partition_comparisons",
    )
    op.drop_table("extraction_partition_comparisons")
    op.drop_column("dataset_partitions", "content_sha256")
