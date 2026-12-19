"""Persist one independently claimable task per extraction partition."""

import sqlalchemy as sa

from alembic import op

revision = "0017_durable_partition_tasks"
down_revision = "0016_extraction_snapshot_date"
branch_labels = None
depends_on = None


def upgrade() -> None:
    active_runs = op.get_bind().execute(
        sa.text(
            "SELECT count(*) FROM extraction_runs "
            "WHERE status IN ('queued', 'running')"
        )
    ).scalar_one()
    if active_runs:
        raise RuntimeError(
            "Drain queued/running extraction runs before enabling durable "
            "partition tasks; no active run was changed."
        )

    op.create_table(
        "extraction_partition_tasks",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("partition_key", sa.String(length=32), nullable=False),
        sa.Column("extraction_date", sa.Date(), nullable=True),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("worker_id", sa.String(length=160), nullable=True),
        sa.Column("lease_id", sa.String(length=36), nullable=True),
        sa.Column("row_count", sa.BigInteger(), nullable=False),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False),
        sa.Column("artifact_bytes", sa.BigInteger(), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("schema_json", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["extraction_runs.run_id"],
            name="fk_extraction_partition_tasks_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("task_id"),
        sa.UniqueConstraint(
            "lease_id",
            name="uq_extraction_partition_tasks_lease_id",
        ),
        sa.UniqueConstraint(
            "run_id",
            "partition_key",
            name="uq_extraction_partition_tasks_run_key",
        ),
    )
    op.create_index(
        "ix_extraction_partition_tasks_status_sequence",
        "extraction_partition_tasks",
        ["status", "sequence_number"],
    )
    op.create_index(
        "ix_extraction_partition_tasks_status_heartbeat",
        "extraction_partition_tasks",
        ["status", "heartbeat_at"],
    )
    op.create_index(
        "ix_extraction_partition_tasks_run_status",
        "extraction_partition_tasks",
        ["run_id", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_extraction_partition_tasks_run_status",
        table_name="extraction_partition_tasks",
    )
    op.drop_index(
        "ix_extraction_partition_tasks_status_heartbeat",
        table_name="extraction_partition_tasks",
    )
    op.drop_index(
        "ix_extraction_partition_tasks_status_sequence",
        table_name="extraction_partition_tasks",
    )
    op.drop_table("extraction_partition_tasks")
