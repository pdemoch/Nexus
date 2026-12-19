from alembic import op
import sqlalchemy as sa

revision = "0005_site_sales_silver"
down_revision = "0004_site_sales_report_629"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "silver_site_sales_record",
        sa.Column("emission_date", sa.Date(), primary_key=True),
        sa.Column("source_run_id", sa.String(length=36), primary_key=True),
        sa.Column("source_row_number", sa.Integer(), primary_key=True),
        sa.Column("source_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("branch_code", sa.Text(), nullable=True),
        sa.Column("location_code", sa.Text(), nullable=True),
        sa.Column("order_code", sa.Text(), nullable=True),
        sa.Column("product_code", sa.Text(), nullable=True),
        sa.Column("customer_code", sa.Text(), nullable=True),
        sa.Column("salesperson_code", sa.Text(), nullable=True),
        sa.Column("quantity_units", sa.Numeric(), nullable=False),
        sa.Column("total_amount_brl", sa.Numeric(), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_site_sales_run",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_silver_site_sales_product_date",
        "silver_site_sales_record",
        ["product_code", "emission_date"],
    )
    op.create_index(
        "ix_silver_site_sales_customer_date",
        "silver_site_sales_record",
        ["customer_code", "emission_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_silver_site_sales_customer_date",
        table_name="silver_site_sales_record",
    )
    op.drop_index(
        "ix_silver_site_sales_product_date",
        table_name="silver_site_sales_record",
    )
    op.drop_table("silver_site_sales_record")
