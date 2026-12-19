from alembic import op
import sqlalchemy as sa

revision = "0001_local_extraction_catalog"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "datasets",
        sa.Column("report_id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("extraction_mode", sa.String(length=20), nullable=False),
        sa.Column("retention_policy", sa.String(length=24), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "dataset_partitions",
        sa.Column(
            "report_id",
            sa.Integer(),
            sa.ForeignKey("datasets.report_id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("partition_key", sa.String(length=32), primary_key=True),
        sa.Column("artifact_path", sa.Text(), nullable=False),
        sa.Column("row_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("artifact_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("schema_json", sa.JSON(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "extraction_runs",
        sa.Column("run_id", sa.String(length=36), primary_key=True),
        sa.Column(
            "report_id",
            sa.Integer(),
            sa.ForeignKey("datasets.report_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("requested_start", sa.Date(), nullable=True),
        sa.Column("requested_end", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("progress_current", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_total", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("row_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("source_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("artifact_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("schema_json", sa.JSON(), nullable=True),
        sa.Column("artifact_paths", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_extraction_runs_status_created",
        "extraction_runs",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_extraction_runs_report_created",
        "extraction_runs",
        ["report_id", "created_at"],
    )
    op.create_index(
        "uq_extraction_runs_active_report",
        "extraction_runs",
        ["report_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
        sqlite_where=sa.text("status IN ('queued', 'running')"),
    )

    datasets = sa.table(
        "datasets",
        sa.column("report_id", sa.Integer()),
        sa.column("name", sa.String()),
        sa.column("extraction_mode", sa.String()),
        sa.column("retention_policy", sa.String()),
        sa.column("description", sa.String()),
        sa.column("active", sa.Boolean()),
    )
    op.bulk_insert(
        datasets,
        [
            {"report_id": 589, "name": "SF1 — Notas de entrada", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 589", "active": True},
            {"report_id": 617, "name": "SD3 — Movimentos de estoque", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 617", "active": True},
            {"report_id": 619, "name": "SB9 — Saldos de estoque", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 619", "active": True},
            {"report_id": 590, "name": "SE2 — Contas a pagar", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 590", "active": True},
            {"report_id": 596, "name": "SE1 — Contas a receber", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 596", "active": True},
            {"report_id": 595, "name": "SF2/SD2 — Notas de saída", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 595", "active": True},
            {"report_id": 592, "name": "SE5 — Movimentação bancária", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 592", "active": True},
            {"report_id": 150, "name": "Pedidos e vendas", "extraction_mode": "date", "retention_policy": "history", "description": "Report Gobi 150", "active": True},
            {"report_id": 152, "name": "SB1 — Cadastro de produtos", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 152", "active": True},
            {"report_id": 614, "name": "Cadastro de fornecedores", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 614", "active": True},
            {"report_id": 188, "name": "Cadastro e hierarquia de clientes", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 188", "active": True},
            {"report_id": 624, "name": "Snapshot diário — report 624", "extraction_mode": "snapshot", "retention_policy": "daily_history", "description": "Report Gobi 624", "active": True},
            {"report_id": 625, "name": "Snapshot — report 625", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 625", "active": True},
            {"report_id": 611, "name": "SA1 — Cadastro de clientes", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 611", "active": True},
            {"report_id": 591, "name": "SG1 — Estrutura de produtos", "extraction_mode": "snapshot", "retention_policy": "current", "description": "Report Gobi 591", "active": True},
        ],
    )


def downgrade() -> None:
    op.drop_index("uq_extraction_runs_active_report", table_name="extraction_runs")
    op.drop_index("ix_extraction_runs_report_created", table_name="extraction_runs")
    op.drop_index("ix_extraction_runs_status_created", table_name="extraction_runs")
    op.drop_table("extraction_runs")
    op.drop_table("dataset_partitions")
    op.drop_table("datasets")
