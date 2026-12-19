import gzip
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.modules.silver.inventory.application.materializer import (
    InventorySilverMaterializationError,
    InventorySilverMaterializer,
)
from app.modules.silver.inventory.infrastructure.persistence.repository import (
    SqlAlchemyInventorySilverRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionRun,
    InventoryCostPositionSnapshot,
    InventoryLotBalanceSnapshot,
)


def _database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _seed_report_and_run(
    sessions,
    run_id: str,
    report_id: int,
    started_at: datetime,
    completed_at: datetime,
) -> None:
    with sessions.begin() as session:
        if session.get(Dataset, report_id) is None:
            session.add(
                Dataset(
                    report_id=report_id,
                    name=f"Report {report_id}",
                    extraction_mode="snapshot",
                    retention_policy="daily_history",
                    description=f"Report Gobi {report_id}",
                    active=True,
                )
            )
        session.add(
            ExtractionRun(
                run_id=run_id,
                report_id=report_id,
                status="completed",
                created_at=started_at,
                started_at=started_at,
                heartbeat_at=completed_at,
                completed_at=completed_at,
                progress_current=1,
                progress_total=1,
                row_count=1,
                source_bytes=1,
                artifact_bytes=1,
                artifact_paths=[],
            )
        )


def _write_artifact(data_dir, relative_path: str, content: str) -> None:
    path = data_dir / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        stream.write(content)


def test_materializer_preserves_codes_duplicates_and_exact_decimals(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    run_completed = run_started + timedelta(seconds=2)
    artifact_path = "report=624/snapshot_date=2026-12-09.jsonl.gz"
    cost_artifact_path = "report=625/snapshot_date=2026-12-09.jsonl.gz"
    source_record = (
        '{"b8_filial":"0101 ","b8_produto":"207023  ",'
        '"b8_local":"01","b8_lotectl":"AUTO160785",'
        '"b8_numlote":"","b8_clifor":null,"b8_loja":null,'
        '"b8_data":"20261209","b8_saldo":1.793}'
    )
    _write_artifact(tmp_path, artifact_path, source_record + "\n" + source_record + "\n")
    _write_artifact(
        tmp_path,
        cost_artifact_path,
        '{"b2_filial":"0101 ","b2_cod":"207023  ",'
        '"b2_local":"01","b2_cm1":2954.6075}\n',
    )

    try:
        _seed_report_and_run(
            sessions,
            "run-624",
            624,
            run_started,
            run_completed,
        )
        _seed_report_and_run(
            sessions,
            "run-625",
            625,
            run_started,
            run_completed,
        )
        with sessions.begin() as session:
            session.add(
                DatasetPartition(
                    report_id=624,
                    partition_key="2026-12-09",
                    artifact_path=artifact_path,
                    source_run_id="run-624",
                    row_count=2,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=run_completed,
                )
            )
            session.add(
                DatasetPartition(
                    report_id=625,
                    partition_key="2026-12-09",
                    artifact_path=cost_artifact_path,
                    source_run_id="run-625",
                    row_count=1,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=run_completed,
                )
            )

        materializer = InventorySilverMaterializer(
            SqlAlchemyInventorySilverRepository(sessions),
            LocalJsonlArtifactReader(tmp_path, exact_numbers=True),
        )
        results = materializer.materialize()
        repeated_results = materializer.materialize()

        with sessions() as session:
            rows = session.scalars(
                select(InventoryLotBalanceSnapshot).order_by(
                    InventoryLotBalanceSnapshot.source_row_number
                )
            ).all()
            cost_rows = session.scalars(
                select(InventoryCostPositionSnapshot)
            ).all()
        assert [(row.source_row_number, row.balance) for row in rows] == [
            (1, Decimal("1.793")),
            (2, Decimal("1.793")),
        ]
        assert all(row.product_code == "207023  " for row in rows)
        assert all(row.branch_code == "0101 " for row in rows)
        assert all(row.source_run_id == "run-624" for row in rows)
        assert [(row.product_code, row.unit_cost_brl) for row in cost_rows] == [
            ("207023  ", Decimal("2954.6075"))
        ]
        assert [result.row_count for result in results] == [2, 1]
        assert repeated_results == []
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_materializer_rolls_back_replacement_when_source_count_mismatches(tmp_path):
    engine, sessions = _database()
    run_started = datetime(2026, 12, 9, 10, tzinfo=timezone.utc)
    run_completed = run_started + timedelta(seconds=2)
    snapshot_date = date(2026, 12, 9)
    artifact_path = "report=624/snapshot_date=2026-12-09.jsonl.gz"
    _write_artifact(
        tmp_path,
        artifact_path,
        '{"b8_filial":"0101","b8_produto":"new",'
        '"b8_local":"01","b8_lotectl":"lot","b8_saldo":2.5}\n',
    )

    try:
        _seed_report_and_run(
            sessions,
            "old-run",
            624,
            run_started - timedelta(days=1),
            run_completed - timedelta(days=1),
        )
        _seed_report_and_run(
            sessions,
            "new-run",
            624,
            run_started,
            run_completed,
        )
        with sessions.begin() as session:
            session.add(
                DatasetPartition(
                    report_id=624,
                    partition_key=snapshot_date.isoformat(),
                    artifact_path=artifact_path,
                    source_run_id="new-run",
                    row_count=2,
                    source_bytes=1,
                    artifact_bytes=1,
                    schema_json={},
                    updated_at=run_completed,
                )
            )
            session.add(
                InventoryLotBalanceSnapshot(
                    snapshot_date=snapshot_date,
                    source_run_id="old-run",
                    source_row_number=1,
                    source_started_at=run_started - timedelta(days=1),
                    source_completed_at=run_completed - timedelta(days=1),
                    branch_code="0101",
                    product_code="old",
                    location_code="01",
                    lot_code="lot",
                    balance=Decimal("3.25"),
                )
            )

        materializer = InventorySilverMaterializer(
            SqlAlchemyInventorySilverRepository(sessions),
            LocalJsonlArtifactReader(tmp_path, exact_numbers=True),
        )
        with pytest.raises(
            InventorySilverMaterializationError,
            match="declara 2 registros, mas foram lidos 1",
        ):
            materializer.materialize()

        with sessions() as session:
            rows = session.scalars(
                select(InventoryLotBalanceSnapshot)
            ).all()
        assert len(rows) == 1
        assert rows[0].source_run_id == "old-run"
        assert rows[0].product_code == "old"
        assert rows[0].balance == Decimal("3.25")
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
