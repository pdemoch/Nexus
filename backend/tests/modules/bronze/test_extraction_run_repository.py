from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    Dataset,
    DatasetPartition,
    ExtractionPartitionComparison,
    ExtractionPartitionTask,
    ExtractionRun,
)
from app.modules.bronze.infrastructure.persistence.extraction_run_repository import (
    SqlAlchemyExtractionRunRepository,
)


def _repository():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return engine, sessions


def _add_dataset_and_run(session, run_id, now, total, status="queued"):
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
        ExtractionRun(
            run_id=run_id,
            report_id=150,
            status=status,
            requested_start=date(2021, 1, 1),
            requested_end=date(2021, 1, total),
            created_at=now,
            started_at=now if status == "running" else None,
            heartbeat_at=now if status == "running" else None,
            progress_current=0,
            progress_total=total,
            row_count=0,
            source_bytes=0,
            artifact_bytes=0,
        )
    )
    for sequence in range(total):
        partition_date = date(2021, 1, sequence + 1)
        session.add(
            ExtractionPartitionTask(
                task_id=f"{run_id}-task-{sequence}",
                run_id=run_id,
                partition_key=partition_date.isoformat(),
                extraction_date=partition_date,
                sequence_number=sequence,
                status="queued",
                attempt_count=0,
                created_at=now,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
            )
        )


def _partition(task, value):
    return {
        "partition_key": task["partition_key"],
        "artifact_path": (
            f"report=150/date={task['partition_key']}.run={task['lease_id']}.jsonl.gz"
        ),
        "row_count": value,
        "source_bytes": value * 10,
        "artifact_bytes": value * 8,
        "content_sha256": str(value) * 64,
        "schema": {"value": ["integer"]},
    }


def test_repository_claims_distinct_tasks_and_completes_parent_monotonically():
    engine, sessions = _repository()
    now = datetime.now(timezone.utc)
    try:
        with sessions.begin() as session:
            _add_dataset_and_run(session, "run-1", now, 2)

        repository = SqlAlchemyExtractionRunRepository(sessions)
        first = repository.claim_next_task("worker-1", now + timedelta(seconds=1))
        second = repository.claim_next_task("worker-2", now + timedelta(seconds=2))

        assert first["task_id"] != second["task_id"]
        assert first["partition_key"] == "2021-01-01"
        assert second["partition_key"] == "2021-01-02"

        first_result = repository.complete_partition_task(
            first["task_id"],
            first["lease_id"],
            _partition(first, 1),
            now + timedelta(seconds=3),
        )
        with sessions() as session:
            run = session.get(ExtractionRun, "run-1")
            assert run.status == "running"
            assert run.progress_current == 1
            assert run.row_count == 1
        assert first_result.run_status is None

        second_result = repository.complete_partition_task(
            second["task_id"],
            second["lease_id"],
            _partition(second, 2),
            now + timedelta(seconds=4),
        )
        with sessions() as session:
            run = session.get(ExtractionRun, "run-1")
            first_partition = session.get(
                DatasetPartition,
                (150, "2021-01-01"),
            )
            comparison = session.get(
                ExtractionPartitionComparison,
                ("run-1", "2021-01-02"),
            )
            assert run.status == "completed"
            assert run.progress_current == run.progress_total == 2
            assert run.row_count == 3
            assert run.source_bytes == 30
            assert run.artifact_bytes == 24
            assert run.schema_json == {"value": ["integer"]}
            assert first_partition.source_run_id == "run-1"
            assert comparison.change_status == "new"
            assert comparison.content_sha256 == "2" * 64
        assert second_result.run_status == "completed"
        assert second_result.duration_seconds == 3
        assert repository.list_referenced_artifact_paths() == {
            _partition(first, 1)["artifact_path"],
            _partition(second, 2)["artifact_path"],
        }
        assert repository.list_active_artifact_ids() == set()
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_partition_replacement_keeps_comparison_and_returns_old_artifact():
    engine, sessions = _repository()
    now = datetime.now(timezone.utc)
    old_path = "report=150/date=2021-01-01.old.jsonl.gz"
    try:
        with sessions.begin() as session:
            _add_dataset_and_run(session, "run-2", now, 1)
            session.add(
                DatasetPartition(
                    report_id=150,
                    partition_key="2021-01-01",
                    artifact_path=old_path,
                    source_run_id=None,
                    row_count=4,
                    source_bytes=40,
                    artifact_bytes=20,
                    content_sha256="a" * 64,
                    schema_json={"value": ["integer"]},
                    updated_at=now,
                )
            )

        repository = SqlAlchemyExtractionRunRepository(sessions)
        task = repository.claim_next_task("worker-1", now + timedelta(seconds=1))
        result = repository.complete_partition_task(
            task["task_id"],
            task["lease_id"],
            _partition(task, 5),
            now + timedelta(seconds=2),
        )

        with sessions() as session:
            comparison = session.get(
                ExtractionPartitionComparison,
                ("run-2", "2021-01-01"),
            )
            assert comparison.change_status == "changed"
            assert comparison.previous_row_count == 4
            assert comparison.row_count == 5
            assert comparison.previous_sha256 == "a" * 64
            assert comparison.content_sha256 == "5" * 64
        assert result.replaced_artifact_path == old_path
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_partition_failure_cancels_pending_work_after_running_tasks_finish():
    engine, sessions = _repository()
    now = datetime.now(timezone.utc)
    try:
        with sessions.begin() as session:
            _add_dataset_and_run(session, "run-3", now, 3)

        repository = SqlAlchemyExtractionRunRepository(sessions)
        first = repository.claim_next_task("worker-1", now + timedelta(seconds=1))
        second = repository.claim_next_task("worker-2", now + timedelta(seconds=2))
        not_terminal = repository.fail_partition_task(
            first["task_id"],
            first["lease_id"],
            "Gobi request failed",
            now + timedelta(seconds=3),
        )
        assert not_terminal.run_status is None

        final = repository.complete_partition_task(
            second["task_id"],
            second["lease_id"],
            _partition(second, 1),
            now + timedelta(seconds=4),
        )
        with sessions() as session:
            run = session.get(ExtractionRun, "run-3")
            error_message = run.error_message
            tasks = session.query(ExtractionPartitionTask).filter_by(
                run_id="run-3"
            ).all()
            assert run.status == "failed"
            assert run.progress_current == 1
            assert run.progress_total == 3
            assert {task.status for task in tasks} == {
                "failed",
                "completed",
                "cancelled",
            }
        assert final.run_status == "failed"
        assert "Gobi request failed" in error_message
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_stale_task_is_requeued_with_a_new_lease():
    engine, sessions = _repository()
    now = datetime.now(timezone.utc)
    try:
        with sessions.begin() as session:
            _add_dataset_and_run(session, "run-4", now, 1, status="running")
            session.flush()
            task = session.get(ExtractionPartitionTask, "run-4-task-0")
            task.status = "running"
            task.attempt_count = 1
            task.lease_id = "old-lease"
            task.worker_id = "dead-worker"
            task.heartbeat_at = now - timedelta(minutes=20)

        repository = SqlAlchemyExtractionRunRepository(sessions)
        repository.recover_stale_tasks(
            cutoff=now - timedelta(minutes=10),
            recovered_at=now,
            max_attempts=3,
        )
        claimed = repository.claim_next_task("worker-2", now + timedelta(seconds=1))

        assert claimed["task_id"] == "run-4-task-0"
        assert claimed["lease_id"] != "old-lease"
        with sessions() as session:
            task = session.get(ExtractionPartitionTask, "run-4-task-0")
            assert task.attempt_count == 2
            assert task.status == "running"
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
