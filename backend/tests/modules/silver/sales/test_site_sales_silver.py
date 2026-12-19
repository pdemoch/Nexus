import gzip
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.modules.silver.sales.site_sales.application.materializer import (
    SiteSalesSilverMaterializationError,
    SiteSalesSilverMaterializer,
)
from app.modules.silver.sales.site_sales.infrastructure.persistence.repository import (
    SqlAlchemySiteSalesSilverRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionRun,
    SiteSalesRecord,
)


def _database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _seed_run(sessions, run_id: str, started_at: datetime, row_count: int) -> None:
    with sessions.begin() as session:
        if session.get(Dataset, 629) is None:
            session.add(
                Dataset(
                    report_id=629,
                    name="Vendas do site Linea",
                    extraction_mode="date",
                    retention_policy="history",
                    description="Report Gobi 629",
                    active=True,
                )
            )
        session.add(
            ExtractionRun(
                run_id=run_id,
                report_id=629,
                status="completed",
                created_at=started_at,
                started_at=started_at,
                heartbeat_at=started_at,
                completed_at=started_at,
                progress_current=1,
                progress_total=1,
                row_count=row_count,
                source_bytes=1,
                artifact_bytes=1,
                artifact_paths=[],
            )
        )


def _write_artifact(data_dir, relative_path: str, records: list[str]) -> None:
    path = data_dir / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for record in records:
            stream.write(record + "\n")


def _source_record(date_value: str = "20261209") -> str:
    return (
        '{"filial":"0101","c6_local":"01","pedido":"000123",'
        '"produto":"207023","cliente":"000456","cod_vendedor":"0007",'
        f'"data_emissao":"{date_value}","qtd":"2","valor":"10.25"}}'
    )


def _materializer(sessions, data_dir):
    return SiteSalesSilverMaterializer(
        SqlAlchemySiteSalesSilverRepository(sessions),
        LocalJsonlArtifactReader(data_dir, exact_numbers=True),
    )


def test_site_sales_materializer_preserves_duplicate_occurrences_and_decimals(
    tmp_path,
):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=629/date=2026-12-09.jsonl.gz"
    record = _source_record()
    _write_artifact(tmp_path, artifact_path, [record, record])

    try:
        _seed_run(sessions, "sales-run", run_started, 2)
        with sessions.begin() as session:
            session.add(
                DatasetPartition(
                    report_id=629,
                    partition_key="2026-12-09",
                    artifact_path=artifact_path,
                    source_run_id="sales-run",
                    row_count=2,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=run_started,
                )
            )

        materializer = _materializer(sessions, tmp_path)
        results = materializer.materialize()
        repeated_results = materializer.materialize()

        with sessions() as session:
            rows = session.scalars(
                select(SiteSalesRecord).order_by(SiteSalesRecord.source_row_number)
            ).all()
        assert [(row.source_row_number, row.quantity_units) for row in rows] == [
            (1, Decimal("2")),
            (2, Decimal("2")),
        ]
        assert [row.total_amount_brl for row in rows] == [
            Decimal("10.25"),
            Decimal("10.25"),
        ]
        assert all(row.product_code == "207023" for row in rows)
        assert all(row.customer_code == "000456" for row in rows)
        assert [result.row_count for result in results] == [2]
        assert [result.row_count for result in repeated_results] == [2]
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_empty_source_partition_clears_previous_silver_rows(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=629/date=2026-12-09-empty.jsonl.gz"
    _write_artifact(tmp_path, artifact_path, [])

    try:
        _seed_run(sessions, "old-run", run_started, 1)
        _seed_run(sessions, "empty-run", run_started, 0)
        with sessions.begin() as session:
            session.add(
                SiteSalesRecord(
                    emission_date=run_started.date(),
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started,
                    source_completed_at=run_started,
                    product_code="old",
                    quantity_units=Decimal("1"),
                    total_amount_brl=Decimal("5.00"),
                )
            )
            session.add(
                DatasetPartition(
                    report_id=629,
                    partition_key="2026-12-09",
                    artifact_path=artifact_path,
                    source_run_id="empty-run",
                    row_count=0,
                    source_bytes=0,
                    artifact_bytes=0,
                    schema_json={},
                    updated_at=run_started,
                )
            )

        results = _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(select(SiteSalesRecord)).all()
        assert results[0].row_count == 0
        assert rows == []
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_invalid_emission_date_rolls_back_partition_replacement(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=629/date=2026-12-09.jsonl.gz"
    _write_artifact(tmp_path, artifact_path, [_source_record("20261210")])

    try:
        _seed_run(sessions, "old-run", run_started, 1)
        _seed_run(sessions, "new-run", run_started, 1)
        with sessions.begin() as session:
            session.add(
                SiteSalesRecord(
                    emission_date=run_started.date(),
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started,
                    source_completed_at=run_started,
                    product_code="old",
                    quantity_units=Decimal("1"),
                    total_amount_brl=Decimal("5.00"),
                )
            )
            session.add(
                DatasetPartition(
                    report_id=629,
                    partition_key="2026-12-09",
                    artifact_path=artifact_path,
                    source_run_id="new-run",
                    row_count=1,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=run_started,
                )
            )

        with pytest.raises(
            SiteSalesSilverMaterializationError,
            match="data_emissao não corresponde à partição",
        ):
            _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(select(SiteSalesRecord)).all()
        assert len(rows) == 1
        assert rows[0].source_run_id == "old-run"
        assert rows[0].product_code == "old"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
