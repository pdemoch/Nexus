import os
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base, Dataset, ExtractionPartitionTask, ExtractionRun
from app.modules.bronze.infrastructure.persistence.extraction_run_repository import (
    SqlAlchemyExtractionRunRepository,
)


@pytest.fixture
def postgres_test_engine():
    database_url = os.getenv("NEXUS2_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Configure NEXUS2_TEST_DATABASE_URL for PostgreSQL integration tests.")

    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        pytest.fail("NEXUS2_TEST_DATABASE_URL precisa apontar para PostgreSQL.")
    if url.database != "nexus2_test":
        pytest.fail(
            "Os testes de integração só podem usar o banco isolado nexus2_test."
        )

    engine = create_engine(
        database_url,
        pool_size=3,
        max_overflow=0,
        pool_pre_ping=True,
    )
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def _add_dataset(session: Session, report_id: int) -> None:
    session.add(
        Dataset(
            report_id=report_id,
            name=f"Report {report_id}",
            extraction_mode="date",
            retention_policy="history",
            description="PostgreSQL worker integration fixture",
            active=True,
        )
    )


def _queued_run(run_id: str, report_id: int, created_at: datetime) -> ExtractionRun:
    run = ExtractionRun(
        run_id=run_id,
        report_id=report_id,
        status="queued",
        requested_start=date(2026, 1, 1),
        requested_end=date(2026, 1, 1),
        created_at=created_at,
        progress_current=0,
        progress_total=1,
        row_count=0,
        source_bytes=0,
        artifact_bytes=0,
    )
    run.partition_tasks = [
        ExtractionPartitionTask(
        task_id=f"{run_id}-task",
        run_id=run_id,
        partition_key="2026-01-01",
        extraction_date=date(2026, 1, 1),
        sequence_number=0,
        status="queued",
        attempt_count=0,
        created_at=created_at,
        row_count=0,
        source_bytes=0,
        artifact_bytes=0,
        )
    ]
    return run


def test_postgres_claim_skips_run_locked_by_another_worker(postgres_test_engine):
    sessions = sessionmaker(
        bind=postgres_test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    now = datetime.now(timezone.utc)
    with sessions.begin() as session:
        _add_dataset(session, 150)
        _add_dataset(session, 152)
        session.add(_queued_run("locked-run", 150, now))
        session.add(_queued_run("available-run", 152, now + timedelta(seconds=1)))

    lock_connection = postgres_test_engine.connect()
    lock_session = Session(bind=lock_connection)
    lock_transaction = lock_session.begin()
    try:
        locked_task = lock_session.scalar(
            select(ExtractionPartitionTask)
            .where(ExtractionPartitionTask.task_id == "locked-run-task")
            .with_for_update()
        )
        assert locked_task is not None

        repository = SqlAlchemyExtractionRunRepository(sessions)
        claimed = repository.claim_next_task(
            "worker-1",
            now + timedelta(seconds=2),
        )
        assert claimed is not None
        assert claimed["run_id"] == "available-run"
    finally:
        lock_transaction.rollback()
        lock_session.close()
        lock_connection.close()

    repository = SqlAlchemyExtractionRunRepository(sessions)
    claimed_after_unlock = repository.claim_next_task(
        "worker-2",
        now + timedelta(seconds=3),
    )
    assert claimed_after_unlock is not None
    assert claimed_after_unlock["run_id"] == "locked-run"


def test_postgres_recovery_requeues_only_stale_partition_tasks(
    postgres_test_engine,
):
    sessions = sessionmaker(
        bind=postgres_test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    now = datetime.now(timezone.utc)
    stale_heartbeat = now - timedelta(minutes=30)
    recent_heartbeat = now - timedelta(minutes=1)

    with sessions.begin() as session:
        _add_dataset(session, 150)
        _add_dataset(session, 152)
        session.add(
            ExtractionRun(
                run_id="stale-run",
                report_id=150,
                status="running",
                requested_start=date(2026, 1, 1),
                requested_end=date(2026, 1, 1),
                created_at=stale_heartbeat,
                started_at=stale_heartbeat,
                heartbeat_at=stale_heartbeat,
                progress_current=0,
                progress_total=1,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
            )
        )
        session.add(
            ExtractionRun(
                run_id="recent-run",
                report_id=152,
                status="running",
                requested_start=date(2026, 1, 1),
                requested_end=date(2026, 1, 1),
                created_at=recent_heartbeat,
                started_at=recent_heartbeat,
                heartbeat_at=recent_heartbeat,
                progress_current=0,
                progress_total=1,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
            )
        )
        session.add_all(
            [
                ExtractionPartitionTask(
                    task_id="stale-task",
                    run_id="stale-run",
                    partition_key="2026-01-01",
                    extraction_date=date(2026, 1, 1),
                    sequence_number=0,
                    status="running",
                    attempt_count=1,
                    created_at=stale_heartbeat,
                    started_at=stale_heartbeat,
                    heartbeat_at=stale_heartbeat,
                    worker_id="dead-worker",
                    lease_id="stale-lease",
                    row_count=0,
                    source_bytes=0,
                    artifact_bytes=0,
                ),
                ExtractionPartitionTask(
                    task_id="recent-task",
                    run_id="recent-run",
                    partition_key="2026-01-01",
                    extraction_date=date(2026, 1, 1),
                    sequence_number=0,
                    status="running",
                    attempt_count=1,
                    created_at=recent_heartbeat,
                    started_at=recent_heartbeat,
                    heartbeat_at=recent_heartbeat,
                    worker_id="active-worker",
                    lease_id="recent-lease",
                    row_count=0,
                    source_bytes=0,
                    artifact_bytes=0,
                ),
            ]
        )

    repository = SqlAlchemyExtractionRunRepository(sessions)
    repository.recover_stale_tasks(
        cutoff=now - timedelta(minutes=10),
        recovered_at=now,
        max_attempts=3,
    )

    with sessions() as session:
        stale = session.get(ExtractionRun, "stale-run")
        recent = session.get(ExtractionRun, "recent-run")
        stale_task = session.get(ExtractionPartitionTask, "stale-task")
        recent_task = session.get(ExtractionPartitionTask, "recent-task")
        assert stale.status == "running"
        assert stale_task.status == "queued"
        assert stale_task.lease_id is None
        assert recent.status == "running"
        assert recent_task.status == "running"
