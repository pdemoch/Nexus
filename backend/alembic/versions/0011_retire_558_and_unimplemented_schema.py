from alembic import op
import sqlalchemy as sa


revision = "0011_clean_schema"
down_revision = "0010_partition_comparisons"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    active_run = bind.execute(
        sa.text(
            """
            SELECT run_id
            FROM extraction_runs
            WHERE report_id = 558 AND status IN ('queued', 'running')
            LIMIT 1
            """
        )
    ).scalar_one_or_none()
    if active_run is not None:
        raise RuntimeError(
            f"Cannot retire report 558 while run {active_run} is active."
        )

    report_558_runs = (
        "SELECT run_id FROM extraction_runs WHERE report_id = 558"
    )
    for table_name in (
        "silver_inventory_lot_balance_snapshot",
        "silver_inventory_cost_position_snapshot",
        "silver_site_sales_record",
        "silver_sales_order_line",
    ):
        bind.execute(
            sa.text(
                f"DELETE FROM {table_name} "
                f"WHERE source_run_id IN ({report_558_runs})"
            )
        )

    bind.execute(
        sa.text(
            f"""
            DELETE FROM extraction_partition_comparisons
            WHERE report_id = 558
                OR run_id IN ({report_558_runs})
                OR previous_source_run_id IN ({report_558_runs})
            """
        )
    )
    bind.execute(
        sa.text("DELETE FROM dataset_partitions WHERE report_id = 558")
    )
    bind.execute(sa.text("DELETE FROM extraction_runs WHERE report_id = 558"))
    bind.execute(sa.text("DELETE FROM datasets WHERE report_id = 558"))
    op.drop_column("datasets", "partition_frequency")

    for table_name in (
        "fact_demand_adjustment",
        "fact_demand_plan",
        "platform_audit_event",
        "planning_cycle_step",
        "commercial_portfolio_assignment",
        "commercial_person_position",
        "mdm_customer",
        "commercial_person",
        "commercial_position",
        "mdm_calendar",
        "demand_layer",
        "planning_cycle",
        "mdm_legal_entity",
        "mdm_product",
        "platform_user",
    ):
        op.drop_table(table_name)


def downgrade() -> None:
    raise NotImplementedError(
        "This migration permanently retires obsolete catalog and schema."
    )
