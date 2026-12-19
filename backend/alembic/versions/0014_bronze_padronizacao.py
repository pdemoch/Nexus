from alembic import op
import sqlalchemy as sa


revision = "0014_bronze_padronizacao"
down_revision = "0012_annual_portfolio_and_budget"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bronze_padronizacao_import",
        sa.Column("import_id", sa.String(length=36), primary_key=True),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=False),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sheet_name", sa.String(length=128), nullable=False),
        sa.Column("headers", sa.JSON(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_bytes > 0 AND row_count > 0",
            name="ck_bronze_padronizacao_import_counts",
        ),
    )
    op.create_index(
        "ix_bronze_padronizacao_imported_at",
        "bronze_padronizacao_import",
        ["imported_at"],
    )
    op.create_table(
        "bronze_padronizacao_import_row",
        sa.Column("import_id", sa.String(length=36), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("raw_cells", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["bronze_padronizacao_import.import_id"],
            name="fk_bronze_padronizacao_import_row_import",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint(
            "import_id",
            "source_row_number",
            name="pk_bronze_padronizacao_import_row",
        ),
        sa.CheckConstraint(
            "source_row_number >= 2",
            name="ck_bronze_padronizacao_import_row_number",
        ),
    )


def downgrade() -> None:
    op.drop_table("bronze_padronizacao_import_row")
    op.drop_index(
        "ix_bronze_padronizacao_imported_at",
        table_name="bronze_padronizacao_import",
    )
    op.drop_table("bronze_padronizacao_import")
