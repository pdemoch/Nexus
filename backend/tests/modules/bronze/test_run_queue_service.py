from datetime import date

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, Dataset, ExtractionPartitionTask
from app.modules.bronze.application.run_queue import (
    DatasetForQueue,
    InvalidRunSelection,
    QueueUnavailable,
    RunConflict,
    RunQueueService,
)
from app.modules.bronze.infrastructure.persistence.run_queue_repository import (
    SqlAlchemyRunQueueRepository,
)


class FakeRunQueueRepository:
    def __init__(self):
        self.datasets = [
            DatasetForQueue(150, "Pedidos e vendas", "date", "history"),
            DatasetForQueue(629, "Vendas do site Linea", "date", "history"),
            DatasetForQueue(152, "Cadastro de produtos", "snapshot", "current"),
            DatasetForQueue(624, "Snapshot diário", "snapshot", "daily_history"),
        ]
        self.active_report_ids = set()
        self.enqueued = []

    def get_active_datasets(self, report_ids):
        return [
            dataset
            for dataset in self.datasets
            if dataset.report_id in report_ids
        ]

    def get_active_report_ids(self, report_ids):
        return self.active_report_ids.intersection(report_ids)

    def enqueue(self, runs):
        self.enqueued = runs
        return []

    def list_runs(self, limit):
        return []


def test_enqueue_maps_date_ranges_and_anchors_snapshots_to_the_queue_date():
    repository = FakeRunQueueRepository()
    service = RunQueueService(
        repository=repository,
        token_configured=True,
        today=date(2026, 12, 9),
    )

    service.enqueue(
        report_ids=[150, 152, 624, 150],
        start_date=date(2021, 1, 1),
        end_date=date(2021, 1, 3),
    )

    assert [run.report_id for run in repository.enqueued] == [150, 152, 624]
    assert repository.enqueued[0].progress_total == 3
    assert repository.enqueued[0].requested_start == date(2021, 1, 1)
    assert [
        task.partition_key for task in repository.enqueued[0].partitions
    ] == ["2021-01-01", "2021-01-03", "2021-01-02"]
    assert repository.enqueued[1].progress_total == 1
    assert repository.enqueued[1].requested_start is None
    assert repository.enqueued[1].snapshot_date == date(2026, 12, 9)
    assert repository.enqueued[1].partitions[0].partition_key == "current"

    daily_snapshot = repository.enqueued[2]
    assert daily_snapshot.snapshot_date == date(2026, 12, 9)
    assert daily_snapshot.partitions[0].partition_key == "2026-12-09"
    assert daily_snapshot.partitions[0].extraction_date is None
    assert repository.enqueued[0].snapshot_date is None


def test_site_sales_report_uses_the_selected_daily_range():
    repository = FakeRunQueueRepository()
    service = RunQueueService(
        repository=repository,
        token_configured=True,
        today=date(2026, 12, 10),
    )

    service.enqueue(
        report_ids=[629],
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 3),
    )

    run = repository.enqueued[0]
    assert run.report_id == 629
    assert run.requested_start == date(2026, 12, 1)
    assert run.requested_end == date(2026, 12, 3)
    assert run.progress_total == 3
    assert [task.extraction_date for task in run.partitions] == [
        date(2026, 12, 1),
        date(2026, 12, 3),
        date(2026, 12, 2),
    ]


def test_repository_persists_parent_and_interleaved_partition_tasks():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    try:
        with sessions() as session:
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
            session.commit()
            queue = RunQueueService(
                repository=SqlAlchemyRunQueueRepository(session),
                token_configured=True,
                today=date(2026, 12, 9),
            )

            run = queue.enqueue(
                [150],
                date(2026, 12, 1),
                date(2026, 12, 4),
            )[0]
            tasks = session.scalars(
                select(ExtractionPartitionTask)
                .where(ExtractionPartitionTask.run_id == run.run_id)
                .order_by(ExtractionPartitionTask.sequence_number)
            ).all()

            assert [task.partition_key for task in tasks] == [
                "2026-12-01",
                "2026-12-04",
                "2026-12-02",
                "2026-12-03",
            ]
            assert [task.status for task in tasks] == ["queued"] * 4
            assert run.progress_total == 4
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.mark.parametrize(
    ("report_ids", "start_date", "end_date", "message"),
    [
        ([150], None, None, "Informe o período"),
        ([999], None, None, "não cadastrados"),
        ([152], date(2021, 1, 2), date(2021, 1, 1), "anterior ou igual"),
        ([152], None, date(2026, 12, 10), "não pode estar no futuro"),
    ],
)
def test_enqueue_rejects_invalid_requests(report_ids, start_date, end_date, message):
    service = RunQueueService(
        repository=FakeRunQueueRepository(),
        token_configured=True,
        today=date(2026, 12, 9),
    )

    with pytest.raises(InvalidRunSelection, match=message):
        service.enqueue(report_ids, start_date, end_date)


def test_enqueue_rejects_missing_token_and_active_report():
    repository = FakeRunQueueRepository()
    unavailable = RunQueueService(
        repository=repository,
        token_configured=False,
        today=date(2026, 12, 9),
    )
    with pytest.raises(QueueUnavailable):
        unavailable.enqueue([152], None, None)

    repository.active_report_ids = {152}
    service = RunQueueService(
        repository=repository,
        token_configured=True,
        today=date(2026, 12, 9),
    )
    with pytest.raises(RunConflict, match="152"):
        service.enqueue([152], None, None)
