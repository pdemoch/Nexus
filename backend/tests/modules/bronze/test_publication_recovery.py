import gzip
import json
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.settings import settings
from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionPartitionTask,
    ExtractionRun,
)
from app.modules.bronze.application.extraction import ExtractionService
from app.modules.bronze.application.extraction_worker import ExtractionWorker
from app.modules.bronze.infrastructure.persistence.extraction_run_repository import (
    SqlAlchemyExtractionRunRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_writer import (
    JsonlArtifactWriter,
)


class OneRowSource:
    @asynccontextmanager
    async def open(self):
        yield self

    async def iter_rows(self, _report_id, _extraction_date):
        yield {"value": "new"}


def _read_rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def _add_running_run(session, run_id, run_date, now, lease_id):
    session.add(
        ExtractionRun(
            run_id=run_id,
            report_id=150,
            status="running",
            requested_start=run_date,
            requested_end=run_date,
            created_at=now,
            started_at=now,
            heartbeat_at=now,
            progress_current=0,
            progress_total=1,
            row_count=0,
            source_bytes=0,
            artifact_bytes=0,
        )
    )
    session.add(
        ExtractionPartitionTask(
            task_id=f"{run_id}-task",
            run_id=run_id,
            partition_key=run_date.isoformat(),
            extraction_date=run_date,
            sequence_number=0,
            status="running",
            attempt_count=1,
            created_at=now,
            started_at=now,
            heartbeat_at=now,
            worker_id="worker-1",
            lease_id=lease_id,
            row_count=0,
            source_bytes=0,
            artifact_bytes=0,
        )
    )


def _worker(sessions, service):
    return ExtractionWorker(
        repository=SqlAlchemyExtractionRunRepository(sessions),
        extractor_factory=lambda: service,
        token="",
        stale_minutes=30,
        worker_id="worker-1",
        artifact_remover=JsonlArtifactWriter.remove_artifact,
    )


def test_catalog_failure_preserves_previous_partition_until_retry_succeeds(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    run_date = date(2026, 12, 8)
    now = datetime.now(timezone.utc)
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    previous = JsonlArtifactWriter(150, "previous-run", "history")
    previous.begin_partition(run_date.isoformat())
    previous.write({"value": "previous"})
    previous_path = previous.commit_partition()[0]
    previous.finalize()
    previous_reference = previous.artifact_reference(previous_path)

    with sessions.begin() as session:
        session.add(
            Dataset(
                report_id=150,
                name="Pedidos e vendas",
                extraction_mode="date",
                retention_policy="history",
                description="Report Gobi 150",
                active=True,
            )
        )
        session.add(
            DatasetPartition(
                report_id=150,
                partition_key=run_date.isoformat(),
                artifact_path=previous_reference,
                row_count=1,
                source_bytes=20,
                artifact_bytes=20,
                schema_json={"value": ["string"]},
                updated_at=now,
            )
        )
        _add_running_run(session, "failed-run", run_date, now, "lease-failed")

    def reject_partition_write(
        _connection,
        _cursor,
        statement,
        _parameters,
        _context,
        _executemany,
    ):
        normalized = statement.lstrip().lower()
        if normalized.startswith(("insert", "update", "delete")) and (
            "dataset_partitions" in normalized
        ):
            raise RuntimeError("Simulated dataset catalog write failure")

    event.listen(engine, "before_cursor_execute", reject_partition_write)
    service = ExtractionService(
        source=OneRowSource(),
        publisher_factory=JsonlArtifactWriter,
    )
    worker = _worker(sessions, service)

    try:
        worker.execute(
            {
                "task_id": "failed-run-task",
                "lease_id": "lease-failed",
                "run_id": "failed-run",
                "report_id": 150,
                "partition_key": run_date.isoformat(),
                "extraction_date": run_date,
            }
        )
    finally:
        event.remove(engine, "before_cursor_execute", reject_partition_write)

    try:
        with sessions() as session:
            partition = session.get(DatasetPartition, (150, run_date.isoformat()))
            run = session.get(ExtractionRun, "failed-run")
            assert partition.artifact_path == previous_reference
            assert run.status == "failed"

        assert previous_path.exists()
        assert _read_rows(tmp_path / previous_reference) == [{"value": "previous"}]

        with sessions.begin() as session:
            _add_running_run(
                session,
                "recovery-run",
                run_date,
                now,
                "lease-recovery",
            )

        worker.execute(
            {
                "task_id": "recovery-run-task",
                "lease_id": "lease-recovery",
                "run_id": "recovery-run",
                "report_id": 150,
                "partition_key": run_date.isoformat(),
                "extraction_date": run_date,
            }
        )

        with sessions() as session:
            partition = session.get(DatasetPartition, (150, run_date.isoformat()))
            run = session.get(ExtractionRun, "recovery-run")
            active_artifact = tmp_path / partition.artifact_path
            assert run.status == "completed"
            assert active_artifact.exists()
            assert _read_rows(active_artifact) == [{"value": "new"}]

        assert not previous_path.exists()
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
