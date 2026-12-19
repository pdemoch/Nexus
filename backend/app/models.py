from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Dataset(Base):
    __tablename__ = "datasets"

    report_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    extraction_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    retention_policy: Mapped[str] = mapped_column(String(24), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    runs: Mapped[list["ExtractionRun"]] = relationship(back_populates="dataset")
    partitions: Mapped[list["DatasetPartition"]] = relationship(back_populates="dataset")


class DatasetPartition(Base):
    __tablename__ = "dataset_partitions"
    __table_args__ = (Index("ix_dataset_partitions_source_run_id", "source_run_id"),)

    report_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.report_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    partition_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    artifact_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_run_id: Mapped[str | None] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_dataset_partitions_source_run_id",
        ),
        nullable=True,
    )
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    source_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    artifact_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    schema_json: Mapped[dict | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    dataset: Mapped[Dataset] = relationship(back_populates="partitions")


class SilverPartitionMaterialization(Base):
    __tablename__ = "silver_partition_materializations"
    __table_args__ = (
        CheckConstraint(
            "source_row_count >= 0 AND output_row_count >= 0",
            name="ck_silver_partition_materializations_counts",
        ),
        Index(
            "ix_silver_partition_materializations_source_run_id",
            "source_run_id",
        ),
    )

    report_id: Mapped[int] = mapped_column(
        ForeignKey(
            "datasets.report_id",
            ondelete="RESTRICT",
            name="fk_silver_partition_materializations_dataset",
        ),
        primary_key=True,
    )
    partition_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_partition_materializations_run",
        ),
        nullable=False,
    )
    source_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    output_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    transformation_version: Mapped[str] = mapped_column(String(40), nullable=False)
    materialized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class ExtractionRun(Base):
    __tablename__ = "extraction_runs"
    __table_args__ = (
        Index("ix_extraction_runs_status_created", "status", "created_at"),
        Index("ix_extraction_runs_report_created", "report_id", "created_at"),
        Index(
            "uq_extraction_runs_active_report",
            "report_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
            sqlite_where=text("status IN ('queued', 'running')"),
        ),
    )

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.report_id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    requested_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    requested_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    snapshot_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress_current: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_total: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    source_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    artifact_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    schema_json: Mapped[dict | None] = mapped_column(JSON)
    artifact_paths: Mapped[list | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)

    dataset: Mapped[Dataset] = relationship(back_populates="runs")
    partition_tasks: Mapped[list["ExtractionPartitionTask"]] = relationship(
        back_populates="run",
    )


class ExtractionPartitionTask(Base):
    __tablename__ = "extraction_partition_tasks"
    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "partition_key",
            name="uq_extraction_partition_tasks_run_key",
        ),
        Index(
            "ix_extraction_partition_tasks_status_sequence",
            "status",
            "sequence_number",
        ),
        Index(
            "ix_extraction_partition_tasks_status_heartbeat",
            "status",
            "heartbeat_at",
        ),
        Index(
            "ix_extraction_partition_tasks_run_status",
            "run_id",
            "status",
        ),
    )

    task_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        ForeignKey("extraction_runs.run_id", ondelete="RESTRICT"),
        nullable=False,
    )
    partition_key: Mapped[str] = mapped_column(String(32), nullable=False)
    extraction_date: Mapped[date | None] = mapped_column(Date)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_id: Mapped[str | None] = mapped_column(String(160))
    lease_id: Mapped[str | None] = mapped_column(String(36), unique=True)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    source_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    artifact_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    artifact_path: Mapped[str | None] = mapped_column(Text)
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    schema_json: Mapped[dict | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    run: Mapped[ExtractionRun] = relationship(back_populates="partition_tasks")


class SilverProduct(Base):
    __tablename__ = "silver_product_catalog"

    product_code: Mapped[str] = mapped_column(Text, primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_product_catalog_run",
        ),
        primary_key=True,
        nullable=False,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    source_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text)
    group_code: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)


class SilverProductCatalogLoad(Base):
    __tablename__ = "silver_product_catalog_load"
    __table_args__ = (
        CheckConstraint(
            "source_row_count >= 0 AND product_count >= 0 "
            "AND duplicate_row_count >= 0 AND conflicting_product_count >= 0",
            name="ck_silver_product_catalog_load_counts",
        ),
    )

    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_product_catalog_load_run",
        ),
        primary_key=True,
    )
    source_row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    product_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicate_row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    conflicting_product_count: Mapped[int] = mapped_column(Integer, nullable=False)
    materialized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class BronzePadronizacaoImport(Base):
    __tablename__ = "bronze_padronizacao_import"
    __table_args__ = (
        CheckConstraint(
            "source_bytes > 0 AND row_count > 0",
            name="ck_bronze_padronizacao_import_counts",
        ),
        Index(
            "ix_bronze_padronizacao_imported_at",
            "imported_at",
        ),
    )

    import_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    artifact_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sheet_name: Mapped[str] = mapped_column(String(128), nullable=False)
    headers: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class BronzePadronizacaoImportRow(Base):
    __tablename__ = "bronze_padronizacao_import_row"
    __table_args__ = (
        ForeignKeyConstraint(
            ["import_id"],
            ["bronze_padronizacao_import.import_id"],
            name="fk_bronze_padronizacao_import_row_import",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "source_row_number >= 2",
            name="ck_bronze_padronizacao_import_row_number",
        ),
    )

    import_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    source_row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    raw_cells: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)


class ExtractionPartitionComparison(Base):
    __tablename__ = "extraction_partition_comparisons"
    __table_args__ = (
        Index(
            "ix_extraction_partition_comparisons_run_status",
            "run_id",
            "change_status",
        ),
    )

    run_id: Mapped[str] = mapped_column(
        ForeignKey("extraction_runs.run_id", ondelete="RESTRICT"),
        primary_key=True,
    )
    partition_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("datasets.report_id", ondelete="RESTRICT"),
        nullable=False,
    )
    previous_source_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("extraction_runs.run_id", ondelete="RESTRICT"),
        nullable=True,
    )
    change_status: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_row_count: Mapped[int | None] = mapped_column(BigInteger)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_source_bytes: Mapped[int | None] = mapped_column(BigInteger)
    source_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_artifact_bytes: Mapped[int | None] = mapped_column(BigInteger)
    artifact_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_sha256: Mapped[str | None] = mapped_column(String(64))
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    compared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class InventoryLotBalanceSnapshot(Base):
    __tablename__ = "silver_inventory_lot_balance_snapshot"
    __table_args__ = (
        Index(
            "ix_silver_inventory_lot_lookup",
            "snapshot_date",
            "branch_code",
            "product_code",
            "location_code",
            "lot_code",
        ),
    )

    snapshot_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_inventory_lot_balance_run",
        ),
        primary_key=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    source_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    branch_code: Mapped[str | None] = mapped_column(Text)
    product_code: Mapped[str | None] = mapped_column(Text)
    location_code: Mapped[str | None] = mapped_column(Text)
    lot_code: Mapped[str | None] = mapped_column(Text)
    lot_number: Mapped[str | None] = mapped_column(Text)
    counterparty_code: Mapped[str | None] = mapped_column(Text)
    counterparty_store: Mapped[str | None] = mapped_column(Text)
    source_date: Mapped[str | None] = mapped_column(Text)
    balance: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)


class InventoryCostPositionSnapshot(Base):
    __tablename__ = "silver_inventory_cost_position_snapshot"
    __table_args__ = (
        Index(
            "ix_silver_inventory_cost_lookup",
            "snapshot_date",
            "branch_code",
            "product_code",
            "location_code",
        ),
    )

    snapshot_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_inventory_cost_position_run",
        ),
        primary_key=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    source_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    branch_code: Mapped[str | None] = mapped_column(Text)
    product_code: Mapped[str | None] = mapped_column(Text)
    location_code: Mapped[str | None] = mapped_column(Text)
    unit_cost_brl: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)


class SiteSalesRecord(Base):
    __tablename__ = "silver_site_sales_record"
    __table_args__ = (
        Index(
            "ix_silver_site_sales_product_date",
            "product_code",
            "emission_date",
        ),
        Index(
            "ix_silver_site_sales_customer_date",
            "customer_code",
            "emission_date",
        ),
    )

    emission_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_site_sales_run",
        ),
        primary_key=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    source_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    branch_code: Mapped[str | None] = mapped_column(Text)
    location_code: Mapped[str | None] = mapped_column(Text)
    order_code: Mapped[str | None] = mapped_column(Text)
    product_code: Mapped[str | None] = mapped_column(Text)
    customer_code: Mapped[str | None] = mapped_column(Text)
    salesperson_code: Mapped[str | None] = mapped_column(Text)
    quantity_units: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    total_amount_brl: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)


class SalesOrderLine(Base):
    __tablename__ = "silver_sales_order_line"
    __table_args__ = (
        Index(
            "ix_silver_sales_order_product_date",
            "product_code",
            "order_date",
        ),
        Index(
            "ix_silver_sales_order_customer_date",
            "customer_store_key",
            "order_date",
        ),
    )

    order_date: Mapped[date] = mapped_column(Date, primary_key=True)
    source_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_silver_sales_order_line_run",
        ),
        primary_key=True,
    )
    source_row_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    source_completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    order_code: Mapped[str | None] = mapped_column(Text)
    customer_order_reference: Mapped[str | None] = mapped_column(Text)
    customer_code: Mapped[str | None] = mapped_column(Text)
    store_code: Mapped[str | None] = mapped_column(Text)
    customer_store_key: Mapped[str | None] = mapped_column(Text)
    product_code: Mapped[str | None] = mapped_column(Text)
    branch_code: Mapped[str | None] = mapped_column(Text)
    invoice_branch_code: Mapped[str | None] = mapped_column(Text)
    location_code: Mapped[str | None] = mapped_column(Text)
    delivery_date_raw: Mapped[str | None] = mapped_column(Text)
    operation_code: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str | None] = mapped_column(Text)
    channel_code: Mapped[str | None] = mapped_column(Text)
    cfop: Mapped[str | None] = mapped_column(Text)
    source_origin: Mapped[str | None] = mapped_column(Text)
    modality: Mapped[str | None] = mapped_column(Text)
    cut_reason_code: Mapped[str | None] = mapped_column(Text)
    cut_reason_description: Mapped[str | None] = mapped_column(Text)
    salesperson_code: Mapped[str | None] = mapped_column(Text)
    quantity_ordered: Mapped[Decimal | None] = mapped_column(Numeric())
    quantity_pending: Mapped[Decimal | None] = mapped_column(Numeric())
    quantity_cut: Mapped[Decimal | None] = mapped_column(Numeric())
    quantity_invoiced: Mapped[Decimal | None] = mapped_column(Numeric())
    quantity_stock: Mapped[Decimal | None] = mapped_column(Numeric())
    quantity_cd: Mapped[Decimal | None] = mapped_column(Numeric())
    amount_ordered: Mapped[Decimal | None] = mapped_column(Numeric())
    amount_pending: Mapped[Decimal | None] = mapped_column(Numeric())
    amount_cut: Mapped[Decimal | None] = mapped_column(Numeric())
    amount_invoiced: Mapped[Decimal | None] = mapped_column(Numeric())
    amount_cd: Mapped[Decimal | None] = mapped_column(Numeric())


class AnnualPortfolioVersion(Base):
    __tablename__ = "annual_portfolio_version"
    __table_args__ = (
        UniqueConstraint(
            "target_year",
            "version_number",
            name="uq_annual_portfolio_version_year_number",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved')",
            name="ck_annual_portfolio_version_status",
        ),
    )

    version_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    target_year: Mapped[int] = mapped_column(Integer, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AnnualPortfolioItem(Base):
    __tablename__ = "annual_portfolio_item"
    __table_args__ = (
        Index(
            "ix_annual_portfolio_item_active",
            "portfolio_version_id",
            "active",
            "product_code",
        ),
    )

    portfolio_version_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_portfolio_version.version_id",
            ondelete="RESTRICT",
            name="fk_annual_portfolio_item_version",
        ),
        primary_key=True,
    )
    product_code: Mapped[str] = mapped_column(Text, primary_key=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AnnualForecastRun(Base):
    __tablename__ = "annual_forecast_run"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'failed')",
            name="ck_annual_forecast_run_status",
        ),
    )

    forecast_run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    portfolio_version_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_portfolio_version.version_id",
            ondelete="RESTRICT",
            name="fk_annual_forecast_portfolio_version",
        ),
        nullable=False,
    )
    target_year: Mapped[int] = mapped_column(Integer, nullable=False)
    cutoff_month: Mapped[date] = mapped_column(Date, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    products_without_history: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    unresolved_account_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    unresolved_row_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    unresolved_quantity: Mapped[Decimal] = mapped_column(
        Numeric(), nullable=False, default=Decimal(0)
    )
    unresolved_accounts: Mapped[list[dict]] = mapped_column(
        JSON, nullable=False, default=list
    )
    source_customer_snapshot_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_annual_forecast_customer_snapshot_run",
        ),
        nullable=False,
    )
    source_product_snapshot_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "extraction_runs.run_id",
            ondelete="RESTRICT",
            name="fk_annual_forecast_product_snapshot_run",
        ),
        nullable=False,
    )
    source_sales_run_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AnnualForecastLine(Base):
    __tablename__ = "annual_forecast_line"
    __table_args__ = (
        ForeignKeyConstraint(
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
        Index(
            "ix_annual_forecast_product_customer_month",
            "forecast_run_id",
            "product_code",
            "customer_tax_id",
            "target_month",
        ),
    )

    forecast_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_forecast_run.forecast_run_id",
            ondelete="RESTRICT",
            name="fk_annual_forecast_line_run",
        ),
        primary_key=True,
    )
    product_code: Mapped[str] = mapped_column(Text, primary_key=True)
    customer_tax_id_type: Mapped[str] = mapped_column(
        String(4), primary_key=True
    )
    customer_tax_id: Mapped[str] = mapped_column(Text, primary_key=True)
    target_month: Mapped[date] = mapped_column(Date, primary_key=True)
    forecast_quantity: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    selected_model: Mapped[str] = mapped_column(String(40), nullable=False)
    backtest_wape: Mapped[Decimal | None] = mapped_column(Numeric())
    history_month_count: Mapped[int] = mapped_column(Integer, nullable=False)


class AnnualForecastCustomer(Base):
    __tablename__ = "annual_forecast_customer"

    forecast_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_forecast_run.forecast_run_id",
            ondelete="RESTRICT",
            name="fk_annual_forecast_customer_run",
        ),
        primary_key=True,
    )
    customer_tax_id_type: Mapped[str] = mapped_column(
        String(4), primary_key=True
    )
    customer_tax_id: Mapped[str] = mapped_column(Text, primary_key=True)
    customer_name: Mapped[str] = mapped_column(Text, nullable=False)
    account_count: Mapped[int] = mapped_column(Integer, nullable=False)


class AnnualBudgetScenario(Base):
    __tablename__ = "annual_budget_scenario"
    __table_args__ = (
        UniqueConstraint(
            "target_year",
            "version_number",
            name="uq_annual_budget_scenario_year_number",
        ),
        CheckConstraint(
            "status IN ('draft', 'approved', 'superseded')",
            name="ck_annual_budget_scenario_status",
        ),
    )

    budget_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    target_year: Mapped[int] = mapped_column(Integer, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    portfolio_version_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_portfolio_version.version_id",
            ondelete="RESTRICT",
            name="fk_annual_budget_portfolio_version",
        ),
        nullable=False,
    )
    forecast_run_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_forecast_run.forecast_run_id",
            ondelete="RESTRICT",
            name="fk_annual_budget_forecast_run",
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AnnualBudgetLine(Base):
    __tablename__ = "annual_budget_line"
    __table_args__ = (
        Index(
            "ix_annual_budget_line_page",
            "budget_id",
            "product_code",
            "customer_tax_id_type",
            "customer_tax_id",
            "target_month",
        ),
        CheckConstraint(
            "budget_quantity >= 0",
            name="ck_annual_budget_line_nonnegative",
        ),
    )

    budget_id: Mapped[str] = mapped_column(
        ForeignKey(
            "annual_budget_scenario.budget_id",
            ondelete="RESTRICT",
            name="fk_annual_budget_line_scenario",
        ),
        primary_key=True,
    )
    product_code: Mapped[str] = mapped_column(Text, primary_key=True)
    customer_tax_id_type: Mapped[str] = mapped_column(
        String(4), primary_key=True
    )
    customer_tax_id: Mapped[str] = mapped_column(Text, primary_key=True)
    target_month: Mapped[date] = mapped_column(Date, primary_key=True)
    forecast_quantity: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    budget_quantity: Mapped[Decimal] = mapped_column(Numeric(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
