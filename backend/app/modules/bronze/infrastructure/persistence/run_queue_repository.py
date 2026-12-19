import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Dataset, ExtractionPartitionTask, ExtractionRun
from app.modules.bronze.application.run_queue import (
    DatasetForQueue,
    QueuedRun,
    RunConflict,
    RunSummary,
)


class SqlAlchemyRunQueueRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_active_datasets(self, report_ids: list[int]) -> list[DatasetForQueue]:
        datasets = self._session.scalars(
            select(Dataset).where(
                Dataset.report_id.in_(report_ids),
                Dataset.active.is_(True),
            )
        ).all()
        return [
            DatasetForQueue(
                report_id=dataset.report_id,
                name=dataset.name,
                extraction_mode=dataset.extraction_mode,
                retention_policy=dataset.retention_policy,
            )
            for dataset in datasets
        ]

    def get_active_report_ids(self, report_ids: list[int]) -> set[int]:
        return set(
            self._session.scalars(
                select(ExtractionRun.report_id).where(
                    ExtractionRun.report_id.in_(report_ids),
                    ExtractionRun.status.in_(("queued", "running")),
                )
            ).all()
        )

    def enqueue(self, runs: list[QueuedRun]) -> list[RunSummary]:
        records = [
            ExtractionRun(
                run_id=run.run_id,
                report_id=run.report_id,
                status="queued",
                requested_start=run.requested_start,
                requested_end=run.requested_end,
                snapshot_date=run.snapshot_date,
                created_at=run.created_at,
                progress_current=0,
                progress_total=run.progress_total,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
            )
            for run in runs
        ]
        tasks = [
            ExtractionPartitionTask(
                task_id=str(uuid.uuid4()),
                run_id=run.run_id,
                partition_key=partition.partition_key,
                extraction_date=partition.extraction_date,
                sequence_number=sequence,
                status="queued",
                attempt_count=0,
                created_at=run.created_at,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
            )
            for run in runs
            for sequence, partition in enumerate(run.partitions)
        ]
        self._session.add_all([*records, *tasks])
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            raise RunConflict(
                "Uma execução para um dos relatórios foi enfileirada simultaneamente."
            ) from error

        return [
            RunSummary(
                run_id=run.run_id,
                report_id=run.report_id,
                report_name=run.report_name,
                status="queued",
                requested_start=run.requested_start,
                requested_end=run.requested_end,
                snapshot_date=run.snapshot_date,
                created_at=run.created_at,
                started_at=None,
                completed_at=None,
                progress_current=0,
                progress_total=run.progress_total,
                row_count=0,
                source_bytes=0,
                artifact_bytes=0,
                schema_json=None,
                artifact_paths=None,
                error_message=None,
            )
            for run in runs
        ]

    def list_runs(self, limit: int) -> list[RunSummary]:
        rows = self._session.execute(
            select(ExtractionRun, Dataset)
            .join(Dataset, Dataset.report_id == ExtractionRun.report_id)
            .order_by(ExtractionRun.created_at.desc())
            .limit(limit)
        ).all()
        return [
            RunSummary(
                run_id=run.run_id,
                report_id=run.report_id,
                report_name=dataset.name,
                status=run.status,
                requested_start=run.requested_start,
                requested_end=run.requested_end,
                snapshot_date=run.snapshot_date,
                created_at=run.created_at,
                started_at=run.started_at,
                completed_at=run.completed_at,
                progress_current=run.progress_current,
                progress_total=run.progress_total,
                row_count=run.row_count,
                source_bytes=run.source_bytes,
                artifact_bytes=run.artifact_bytes,
                schema_json=run.schema_json,
                artifact_paths=run.artifact_paths,
                error_message=run.error_message,
            )
            for run, dataset in rows
        ]
