from alembic import op
import sqlalchemy as sa


revision = "0009_sales_order_silver"
down_revision = "0008_nexus_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "silver_sales_order_line",
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column("source_run_id", sa.String(length=36), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("source_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("order_code", sa.Text(), nullable=True),
        sa.Column("customer_order_reference", sa.Text(), nullable=True),
        sa.Column("customer_code", sa.Text(), nullable=True),
        sa.Column("store_code", sa.Text(), nullable=True),
        sa.Column("customer_store_key", sa.Text(), nullable=True),
        sa.Column("product_code", sa.Text(), nullable=True),
        sa.Column("branch_code", sa.Text(), nullable=True),
        sa.Column("invoice_branch_code", sa.Text(), nullable=True),
        sa.Column("location_code", sa.Text(), nullable=True),
        sa.Column("delivery_date_raw", sa.Text(), nullable=True),
        sa.Column("operation_code", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("channel_code", sa.Text(), nullable=True),
        sa.Column("cfop", sa.Text(), nullable=True),
        sa.Column("source_origin", sa.Text(), nullable=True),
        sa.Column("modality", sa.Text(), nullable=True),
        sa.Column("cut_reason_code", sa.Text(), nullable=True),
        sa.Column("cut_reason_description", sa.Text(), nullable=True),
        sa.Column("salesperson_code", sa.Text(), nullable=True),
        sa.Column("quantity_ordered", sa.Numeric(), nullable=True),
        sa.Column("quantity_pending", sa.Numeric(), nullable=True),
        sa.Column("quantity_cut", sa.Numeric(), nullable=True),
        sa.Column("quantity_invoiced", sa.Numeric(), nullable=True),
        sa.Column("quantity_stock", sa.Numeric(), nullable=True),
        sa.Column("quantity_cd", sa.Numeric(), nullable=True),
        sa.Column("amount_ordered", sa.Numeric(), nullable=True),
        sa.Column("amount_pending", sa.Numeric(), nullable=True),
        sa.Column("amount_cut", sa.Numeric(), nullable=True),
        sa.Column("amount_invoiced", sa.Numeric(), nullable=True),
        sa.Column("amount_cd", sa.Numeric(), nullable=True),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_sales_order_line_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "order_date",
            "source_run_id",
            "source_row_number",
            name="pk_silver_sales_order_line",
        ),
    )
    op.create_index(
        "ix_silver_sales_order_product_date",
        "silver_sales_order_line",
        ["product_code", "order_date"],
    )
    op.create_index(
        "ix_silver_sales_order_customer_date",
        "silver_sales_order_line",
        ["customer_store_key", "order_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_silver_sales_order_customer_date",
        table_name="silver_sales_order_line",
    )
    op.drop_index(
        "ix_silver_sales_order_product_date",
        table_name="silver_sales_order_line",
    )
    op.drop_table("silver_sales_order_line")
