from alembic import op
import sqlalchemy as sa


revision = "0012_annual_portfolio_and_budget"
down_revision = "0011_clean_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "annual_portfolio_version",
        sa.Column("version_id", sa.String(length=36), primary_key=True),
        sa.Column("target_year", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "target_year",
            "version_number",
            name="uq_annual_portfolio_version_year_number",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved')",
            name="ck_annual_portfolio_version_status",
        ),
    )
    op.create_table(
        "annual_portfolio_item",
        sa.Column("portfolio_version_id", sa.String(length=36), nullable=False),
        sa.Column("product_code", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["portfolio_version_id"],
            ["annual_portfolio_version.version_id"],
            name="fk_annual_portfolio_item_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "portfolio_version_id",
            "product_code",
            name="pk_annual_portfolio_item",
        ),
    )
    op.create_index(
        "ix_annual_portfolio_item_active",
        "annual_portfolio_item",
        ["portfolio_version_id", "active", "product_code"],
    )
    op.create_table(
        "annual_forecast_run",
        sa.Column("forecast_run_id", sa.String(length=36), primary_key=True),
        sa.Column("portfolio_version_id", sa.String(length=36), nullable=False),
        sa.Column("target_year", sa.Integer(), nullable=False),
        sa.Column("cutoff_month", sa.Date(), nullable=False),
        sa.Column("algorithm_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "products_without_history",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "unresolved_account_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "unresolved_row_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "unresolved_quantity",
            sa.Numeric(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "unresolved_accounts",
            sa.JSON(),
            nullable=False,
            server_default="[]",
        ),
        sa.Column(
            "source_customer_snapshot_run_id",
            sa.String(length=36),
            nullable=False,
        ),
        sa.Column(
            "source_product_snapshot_run_id",
            sa.String(length=36),
            nullable=False,
        ),
        sa.Column("source_sales_run_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["portfolio_version_id"],
            ["annual_portfolio_version.version_id"],
            name="fk_annual_forecast_portfolio_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_customer_snapshot_run_id"],
            ["extraction_runs.run_id"],
            name="fk_annual_forecast_customer_snapshot_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_product_snapshot_run_id"],
            ["extraction_runs.run_id"],
            name="fk_annual_forecast_product_snapshot_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'failed')",
            name="ck_annual_forecast_run_status",
        ),
    )
    op.create_index(
        "ix_annual_forecast_run_year_created",
        "annual_forecast_run",
        ["target_year", "created_at"],
    )
    op.create_table(
        "annual_forecast_customer",
        sa.Column("forecast_run_id", sa.String(length=36), nullable=False),
        sa.Column("customer_tax_id_type", sa.String(length=4), nullable=False),
        sa.Column("customer_tax_id", sa.Text(), nullable=False),
        sa.Column("customer_name", sa.Text(), nullable=False),
        sa.Column("account_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["forecast_run_id"],
            ["annual_forecast_run.forecast_run_id"],
            name="fk_annual_forecast_customer_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "forecast_run_id",
            "customer_tax_id_type",
            "customer_tax_id",
            name="pk_annual_forecast_customer",
        ),
    )
    op.create_table(
        "annual_forecast_line",
        sa.Column("forecast_run_id", sa.String(length=36), nullable=False),
        sa.Column("product_code", sa.Text(), nullable=False),
        sa.Column("customer_tax_id_type", sa.String(length=4), nullable=False),
        sa.Column("customer_tax_id", sa.Text(), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=False),
        sa.Column("forecast_quantity", sa.Numeric(), nullable=False),
        sa.Column("selected_model", sa.String(length=40), nullable=False),
        sa.Column("backtest_wape", sa.Numeric(), nullable=True),
        sa.Column("history_month_count", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["forecast_run_id"],
            ["annual_forecast_run.forecast_run_id"],
            name="fk_annual_forecast_line_run",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "forecast_run_id",
                "customer_tax_id_type",
                "customer_tax_id",
            ],
            [
                "annual_forecast_customer.forecast_run_id",
                "annual_forecast_customer.customer_tax_id_type",
                "annual_forecast_customer.customer_tax_id",
            ],
            name="fk_annual_forecast_line_customer",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "forecast_run_id",
            "product_code",
            "customer_tax_id_type",
            "customer_tax_id",
            "target_month",
            name="pk_annual_forecast_line",
        ),
    )
    op.create_index(
        "ix_annual_forecast_product_customer_month",
        "annual_forecast_line",
        [
            "forecast_run_id",
            "product_code",
            "customer_tax_id",
            "target_month",
        ],
    )
    op.create_table(
        "annual_budget_scenario",
        sa.Column("budget_id", sa.String(length=36), primary_key=True),
        sa.Column("target_year", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("portfolio_version_id", sa.String(length=36), nullable=False),
        sa.Column("forecast_run_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["portfolio_version_id"],
            ["annual_portfolio_version.version_id"],
            name="fk_annual_budget_portfolio_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["forecast_run_id"],
            ["annual_forecast_run.forecast_run_id"],
            name="fk_annual_budget_forecast_run",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "target_year",
            "version_number",
            name="uq_annual_budget_scenario_year_number",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'superseded')",
            name="ck_annual_budget_scenario_status",
        ),
    )
    op.create_table(
        "annual_budget_line",
        sa.Column("budget_id", sa.String(length=36), nullable=False),
        sa.Column("product_code", sa.Text(), nullable=False),
        sa.Column("customer_tax_id_type", sa.String(length=4), nullable=False),
        sa.Column("customer_tax_id", sa.Text(), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=False),
        sa.Column("forecast_quantity", sa.Numeric(), nullable=False),
        sa.Column("budget_quantity", sa.Numeric(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["budget_id"],
            ["annual_budget_scenario.budget_id"],
            name="fk_annual_budget_line_scenario",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "budget_id",
            "product_code",
            "customer_tax_id_type",
            "customer_tax_id",
            "target_month",
            name="pk_annual_budget_line",
        ),
        sa.CheckConstraint(
            "budget_quantity >= 0",
            name="ck_annual_budget_line_nonnegative",
        ),
    )
    op.create_index(
        "ix_annual_budget_line_page",
        "annual_budget_line",
        [
            "budget_id",
            "product_code",
            "customer_tax_id_type",
            "customer_tax_id",
            "target_month",
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_annual_budget_line_page", table_name="annual_budget_line")
    op.drop_table("annual_budget_line")
    op.drop_table("annual_budget_scenario")
    op.drop_index(
        "ix_annual_forecast_product_customer_month",
        table_name="annual_forecast_line",
    )
    op.drop_table("annual_forecast_line")
    op.drop_table("annual_forecast_customer")
    op.drop_index(
        "ix_annual_forecast_run_year_created",
        table_name="annual_forecast_run",
    )
    op.drop_table("annual_forecast_run")
    op.drop_index(
        "ix_annual_portfolio_item_active",
        table_name="annual_portfolio_item",
    )
    op.drop_table("annual_portfolio_item")
    op.drop_table("annual_portfolio_version")
