from alembic import op
import sqlalchemy as sa

revision = "0006_sales_targets_report_558"
down_revision = "0005_site_sales_silver"
branch_labels = None
depends_on = None


def upgrade() -> None:
    datasets = sa.table(
        "datasets",
        sa.column("report_id", sa.Integer()),
        sa.column("name", sa.String()),
        sa.column("extraction_mode", sa.String()),
        sa.column("retention_policy", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("active", sa.Boolean()),
    )
    op.bulk_insert(
        datasets,
        [
            {
                "report_id": 558,
                "name": "Metas de venda — report 558",
                "extraction_mode": "date",
                "retention_policy": "history",
                "description": "Report Gobi 558 — metas de venda histórica",
                "active": True,
            }
        ],
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM datasets WHERE report_id = 558"))
