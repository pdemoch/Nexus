from alembic import op
import sqlalchemy as sa


revision = "0013_silver_product_catalog"
down_revision = "0012_annual_portfolio_and_budget"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "silver_product_catalog_load",
        sa.Column("source_run_id", sa.String(length=36), primary_key=True),
        sa.Column("source_row_count", sa.Integer(), nullable=False),
        sa.Column("product_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_row_count", sa.Integer(), nullable=False),
        sa.Column("conflicting_product_count", sa.Integer(), nullable=False),
        sa.Column("materialized_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_product_catalog_load_run",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "source_row_count >= 0 AND product_count >= 0 "
            "AND duplicate_row_count >= 0 AND conflicting_product_count >= 0",
            name="ck_silver_product_catalog_load_counts",
        ),
    )
    op.create_table(
        "silver_product_catalog",
        sa.Column("product_code", sa.Text(), nullable=False),
        sa.Column("source_run_id", sa.String(length=36), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("source_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("group_code", sa.Text()),
        sa.Column("category", sa.Text()),
        sa.ForeignKeyConstraint(
            ["source_run_id"],
            ["extraction_runs.run_id"],
            name="fk_silver_product_catalog_run",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "product_code",
            "source_run_id",
            name="pk_silver_product_catalog",
        ),
    )


def downgrade() -> None:
    op.drop_table("silver_product_catalog")
    op.drop_table("silver_product_catalog_load")
