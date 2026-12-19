from alembic import op
import sqlalchemy as sa

revision = "0003_inventory_silver"
down_revision = "0002_625_daily_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "dataset_partitions",
        sa.Column("source_run_id", sa.String(length=36), nullable=True),
    )

    bind = op.get_bind()
    partitions = sa.table(
        "dataset_partitions",
        sa.column("report_id", sa.Integer()),
        sa.column("partition_key", sa.String()),
        sa.column("artifact_path", sa.Text()),
        sa.column("source_run_id", sa.String(length=36)),
    )
    runs = sa.table(
        "extraction_runs",
        sa.column("run_id", sa.String(length=36)),
        sa.column("report_id", sa.Integer()),
        sa.column("status", sa.String()),
        sa.column("completed_at", sa.DateTime(timezone=True)),
        sa.column("artifact_paths", sa.JSON()),
    )
    run_by_artifact: dict[tuple[int, str], str] = {}
    completed_runs = bind.execute(
        sa.select(
            runs.c.run_id,
            runs.c.report_id,
            runs.c.artifact_paths,
        )
        .where(
            runs.c.status == "completed",
            runs.c.artifact_paths.is_not(None),
        )
        .order_by(runs.c.completed_at)
    ).all()
    for run_id, report_id, artifact_paths in completed_runs:
        if not isinstance(artifact_paths, list):
            continue
        for artifact_path in artifact_paths:
            if isinstance(artifact_path, str):
                run_by_artifact[(report_id, artifact_path)] = run_id

    stored_partitions = bind.execute(
        sa.select(
            partitions.c.report_id,
            partitions.c.partition_key,
            partitions.c.artifact_path,
        )
    ).all()
    for report_id, partition_key, artifact_path in stored_partitions:
        source_run_id = run_by_artifact.get((report_id, artifact_path))
        if source_run_id is not None:
            bind.execute(
                sa.update(partitions)
                .where(
                    partitions.c.report_id == report_id,
                    partitions.c.partition_key == partition_key,
                )
                .values(source_run_id=source_run_id)
            )

    op.create_foreign_key(
        "fk_dataset_partitions_source_run_id",
        "dataset_partitions",
        "extraction_runs",
        ["source_run_id"],
        ["run_id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_dataset_partitions_source_run_id",
        "dataset_partitions",
        ["source_run_id"],
    )
    op.create_table(
        "silver_inventory_lot_balance_snapshot",
        sa.Column("snapshot_date", sa.Date(), primary_key=True),
        sa.Column("source_run_id", sa.String(length=36), primary_key=True),
        sa.Column("source_row_number", sa.Integer(), primary_key=True),
        sa.Column("source_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("branch_code", sa.Text(), nullable=True),
        sa.Column("product_code", sa.Text(), nullable=True),
        sa.Column("location_code", sa.Text(), nullable=True),
        sa.Column("lot_code", sa.Text(), nullable=True),
        sa.Column("lot_number", sa.Text(), nullable=True),
        sa.Column("counterparty_code", sa.Text(), nullable=True),
        sa.Column("counterparty_store", sa.Text(), nullable=True),
        sa.Column("source_date", sa.Text(), nullable=True),
        sa.Column("balance", sa.Numeric(), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_inventory_lot_balance_run",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_silver_inventory_lot_lookup",
        "silver_inventory_lot_balance_snapshot",
        [
            "snapshot_date",
            "branch_code",
            "product_code",
            "location_code",
            "lot_code",
        ],
    )
    op.create_table(
        "silver_inventory_cost_position_snapshot",
        sa.Column("snapshot_date", sa.Date(), primary_key=True),
        sa.Column("source_run_id", sa.String(length=36), primary_key=True),
        sa.Column("source_row_number", sa.Integer(), primary_key=True),
        sa.Column("source_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("branch_code", sa.Text(), nullable=True),
        sa.Column("product_code", sa.Text(), nullable=True),
        sa.Column("location_code", sa.Text(), nullable=True),
        sa.Column("unit_cost_brl", sa.Numeric(), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_inventory_cost_position_run",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_silver_inventory_cost_lookup",
        "silver_inventory_cost_position_snapshot",
        [
            "snapshot_date",
            "branch_code",
            "product_code",
            "location_code",
        ],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_silver_inventory_cost_lookup",
        table_name="silver_inventory_cost_position_snapshot",
    )
    op.drop_table("silver_inventory_cost_position_snapshot")
    op.drop_index(
        "ix_silver_inventory_lot_lookup",
        table_name="silver_inventory_lot_balance_snapshot",
    )
    op.drop_table("silver_inventory_lot_balance_snapshot")
    op.drop_index(
        "ix_dataset_partitions_source_run_id",
        table_name="dataset_partitions",
    )
    op.drop_constraint(
        "fk_dataset_partitions_source_run_id",
        "dataset_partitions",
        type_="foreignkey",
    )
    op.drop_column("dataset_partitions", "source_run_id")
