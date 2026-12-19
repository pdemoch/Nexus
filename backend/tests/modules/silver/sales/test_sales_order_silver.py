import gzip
import json
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionRun,
    SalesOrderLine,
    SilverPartitionMaterialization,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.modules.silver.sales.orders.application.materializer import (
    SalesOrderSilverMaterializationError,
    SalesOrderSilverMaterializer,
    SalesOrderSourcePartition,
)
from app.modules.silver.sales.orders.infrastructure.persistence.repository import (
    SqlAlchemySalesOrderSilverRepository,
)


def _database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _seed_run(
    sessions,
    run_id: str,
    started_at: datetime,
    row_count: int,
) -> None:
    with sessions.begin() as session:
        if session.get(Dataset, 150) is None:
            session.add(
                Dataset(
                    report_id=150,
                    name="Pedidos e faturamento",
                    extraction_mode="date",
                    retention_policy="history",
                    description="Report Gobi 150",
                    active=True,
                )
            )
        session.add(
            ExtractionRun(
                run_id=run_id,
                report_id=150,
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


def _write_artifact(data_dir, relative_path: str, records: list[dict]) -> None:
    path = data_dir / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for record in records:
            encoded = json.dumps(record, default=str)
            for field, value in record.items():
                if isinstance(value, Decimal):
                    encoded = encoded.replace(
                        f"{json.dumps(field)}: {json.dumps(str(value))}",
                        f"{json.dumps(field)}: {format(value, 'f')}",
                    )
            stream.write(encoded + "\n")


def _source_record(**overrides) -> dict:
    record = {
        "id": "API-ID-IGNORED",
        "dtapedido": "20261209",
        "dtaentrega": "20261215",
        "pedido": "000123",
        "pedido_cliente": "PO-99",
        "cliente": "000456",
        "loja": "01",
        "produto": "00207023",
        "filial": "0101",
        "filialestfatu": "0102",
        "local": "01",
        "operacao": "50",
        "status": "Aberto",
        "canal": "ATACADO",
        "cfop": "5102",
        "origem": "ERP",
        "modalidade": "NORMAL",
        "cod_motivo_corte": "C01",
        "desc_motivo_corte": "Corte",
        "qtpedido": "10.250",
        "qtpendencia": "2.125",
        "qtcorte": "0.500",
        "qtfatura": "7.625",
        "qtestoque": "3.000",
        "qtcd": "1.250",
        "vlpedido": "1234.5678",
        "vlpendencia": "256.2500",
        "vlcorte": "61.7284",
        "vlfatura": "916.5894",
        "vlcd": "154.3209",
        "razaosocial": "Não deve ser usada na Silver",
        "vendedor": "0007",
        "regional": "IGNORADA",
    }
    record.update(overrides)
    return record


def _materializer(sessions, data_dir):
    return SalesOrderSilverMaterializer(
        SqlAlchemySalesOrderSilverRepository(sessions),
        LocalJsonlArtifactReader(data_dir, exact_numbers=True),
    )


def _add_partition(
    sessions,
    run_id: str,
    artifact_path: str,
    row_count: int,
    updated_at: datetime,
    partition_key: str = "2026-12-09",
) -> None:
    with sessions.begin() as session:
        session.add(
            DatasetPartition(
                report_id=150,
                partition_key=partition_key,
                artifact_path=artifact_path,
                source_run_id=run_id,
                row_count=row_count,
                source_bytes=1 if row_count else 0,
                artifact_bytes=1 if row_count else 0,
                schema_json={},
                updated_at=updated_at,
            )
        )


def test_materializer_preserves_occurrences_exact_decimals_and_composite_key(
    tmp_path,
):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=150/date=2026-12-09.jsonl.gz"
    first = _source_record(
        qtpedido=Decimal("10.250"),
        vlpedido=Decimal("1234.5678"),
    )
    second = _source_record(
        status="Faturado",
        qtpedido=Decimal("10.250"),
        vlpedido=Decimal("1234.5678"),
    )
    _write_artifact(tmp_path, artifact_path, [first, second])

    try:
        _seed_run(sessions, "sales-order-run", run_started, 2)
        _add_partition(sessions, "sales-order-run", artifact_path, 2, run_started)

        results = _materializer(sessions, tmp_path).materialize()
        repeated_results = _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(
                select(SalesOrderLine).order_by(SalesOrderLine.source_row_number)
            ).all()
        assert [(row.source_row_number, row.status) for row in rows] == [
            (1, "Aberto"),
            (2, "Faturado"),
        ]
        assert all(row.order_code == "000123" for row in rows)
        assert all(row.source_run_id == "sales-order-run" for row in rows)
        assert all(row.customer_store_key == "000456_01" for row in rows)
        assert all(row.product_code == "00207023" for row in rows)
        assert all(row.salesperson_code == "0007" for row in rows)
        assert [row.quantity_pending for row in rows] == [
            Decimal("2.125"),
            Decimal("2.125"),
        ]
        assert [row.amount_ordered for row in rows] == [
            Decimal("1234.5678"),
            Decimal("1234.5678"),
        ]
        assert not hasattr(rows[0], "id")
        assert not hasattr(rows[0], "customer_name")
        assert [result.row_count for result in results] == [2]
        assert repeated_results == []
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_empty_source_partition_clears_previous_silver_rows(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=150/date=2026-12-09-empty.jsonl.gz"
    _write_artifact(tmp_path, artifact_path, [])

    try:
        _seed_run(sessions, "old-run", run_started, 1)
        _seed_run(sessions, "empty-run", run_started, 0)
        with sessions.begin() as session:
            session.add(
                SalesOrderLine(
                    order_date=run_started.date(),
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started,
                    source_completed_at=run_started,
                    order_code="old",
                )
            )
        _add_partition(sessions, "empty-run", artifact_path, 0, run_started)

        results = _materializer(sessions, tmp_path).materialize()
        repeated_results = _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(select(SalesOrderLine)).all()
            materialization = session.get(
                SilverPartitionMaterialization,
                (150, "2026-12-09"),
            )
        assert results[0].row_count == 0
        assert rows == []
        assert repeated_results == []
        assert materialization is not None
        assert materialization.source_run_id == "empty-run"
        assert materialization.source_row_count == 0
        assert materialization.output_row_count == 0
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_invalid_order_date_rolls_back_partition_replacement(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=150/date=2026-12-09.jsonl.gz"
    _write_artifact(
        tmp_path,
        artifact_path,
        [_source_record(dtapedido="20261210")],
    )

    try:
        _seed_run(sessions, "old-run", run_started, 1)
        _seed_run(sessions, "new-run", run_started, 1)
        with sessions.begin() as session:
            session.add(
                SalesOrderLine(
                    order_date=run_started.date(),
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started,
                    source_completed_at=run_started,
                    order_code="old",
                )
            )
        _add_partition(sessions, "new-run", artifact_path, 1, run_started)

        with pytest.raises(
            SalesOrderSilverMaterializationError,
            match="dtapedido não corresponde à partição",
        ):
            _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(select(SalesOrderLine)).all()
        assert len(rows) == 1
        assert rows[0].source_run_id == "old-run"
        assert rows[0].order_code == "old"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_source_count_mismatch_rolls_back_partition_replacement(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    artifact_path = "report=150/date=2026-12-09.jsonl.gz"
    _write_artifact(tmp_path, artifact_path, [_source_record()])

    try:
        _seed_run(sessions, "old-run", run_started, 1)
        _seed_run(sessions, "new-run", run_started, 2)
        with sessions.begin() as session:
            session.add(
                SalesOrderLine(
                    order_date=run_started.date(),
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started,
                    source_completed_at=run_started,
                    order_code="old",
                )
            )
        _add_partition(sessions, "new-run", artifact_path, 2, run_started)

        with pytest.raises(
            SalesOrderSilverMaterializationError,
            match="origem declara 2 registros, mas foram lidos 1",
        ):
            _materializer(sessions, tmp_path).materialize()

        with sessions() as session:
            rows = session.scalars(select(SalesOrderLine)).all()
        assert len(rows) == 1
        assert rows[0].source_run_id == "old-run"
        assert rows[0].order_code == "old"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_materializer_only_processes_requested_date_range(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 11, 1, 10, tzinfo=timezone.utc)
    november_path = "report=150/date=2026-11-01.jsonl.gz"
    december_path = "report=150/date=2026-12-09.jsonl.gz"
    _write_artifact(
        tmp_path,
        november_path,
        [_source_record(dtapedido="20261101")],
    )
    _write_artifact(tmp_path, december_path, [_source_record()])

    try:
        _seed_run(sessions, "november-run", run_started, 1)
        _seed_run(
            sessions,
            "december-run",
            datetime(2026, 12, 9, 10, tzinfo=timezone.utc),
            1,
        )
        _add_partition(
            sessions,
            "november-run",
            november_path,
            1,
            run_started,
            partition_key="2026-11-01",
        )
        _add_partition(
            sessions,
            "december-run",
            december_path,
            1,
            datetime(2026, 12, 9, 10, tzinfo=timezone.utc),
        )

        results = _materializer(sessions, tmp_path).materialize(
            date(2026, 11, 1),
            date(2026, 11, 30),
        )

        assert [(result.partition_key, result.row_count) for result in results] == [
            ("2026-11-01", 1)
        ]
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_materializer_rejects_reversed_date_range(tmp_path):
    engine, sessions = _database()
    try:
        with pytest.raises(
            SalesOrderSilverMaterializationError,
            match="data inicial não pode ser posterior",
        ):
            _materializer(sessions, tmp_path).materialize(
                date(2026, 11, 30),
                date(2026, 11, 1),
            )
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
