from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Dataset, DatasetPartition, ExtractionRun
from app.modules.bronze.application.datasets import (
    DatasetInfo,
    DatasetOverview,
    PartitionInfo,
)
from app.modules.bronze.application.run_queue import RunSummary


class SqlAlchemyDatasetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_overviews(self) -> list[DatasetOverview]:
        datasets = self._session.scalars(
            select(Dataset)
            .where(Dataset.active.is_(True))
            .order_by(Dataset.report_id)
        ).all()
        ranked_runs = (
            select(
                ExtractionRun.run_id.label("run_id"),
                func.row_number()
                .over(
                    partition_by=ExtractionRun.report_id,
                    order_by=(
                        ExtractionRun.created_at.desc(),
                        ExtractionRun.run_id.desc(),
                    ),
                )
                .label("run_rank"),
            )
            .subquery()
        )
        latest_runs = self._session.scalars(
            select(ExtractionRun)
            .join(ranked_runs, ranked_runs.c.run_id == ExtractionRun.run_id)
            .where(ranked_runs.c.run_rank == 1)
        ).all()
        partition_totals = self._session.execute(
            select(
                DatasetPartition.report_id,
                func.sum(DatasetPartition.row_count),
                func.sum(DatasetPartition.artifact_bytes),
            )
            .join(Dataset, Dataset.report_id == DatasetPartition.report_id)
            .group_by(DatasetPartition.report_id)
        ).all()
        totals_by_report = {
            report_id: (int(rows or 0), int(size or 0))
            for report_id, rows, size in partition_totals
        }
        latest_by_report: dict[int, ExtractionRun] = {}
        for run in latest_runs:
            latest_by_report.setdefault(run.report_id, run)

        return [
            DatasetOverview(
                report_id=dataset.report_id,
                name=dataset.name,
                extraction_mode=dataset.extraction_mode,
                retention_policy=dataset.retention_policy,
                description=dataset.description,
                stored_rows=totals_by_report.get(dataset.report_id, (0, 0))[0],
                stored_bytes=totals_by_report.get(dataset.report_id, (0, 0))[1],
                latest_run=(
                    self._run_summary(
                        latest_by_report[dataset.report_id],
                        dataset.name,
                    )
                    if dataset.report_id in latest_by_report
                    else None
                ),
            )
            for dataset in datasets
        ]

    def get_dataset(self, report_id: int) -> DatasetInfo | None:
        dataset = self._session.scalar(
            select(Dataset).where(
                Dataset.report_id == report_id,
                Dataset.active.is_(True),
            )
        )
        if dataset is None:
            return None
        return DatasetInfo(
            report_id=dataset.report_id,
            name=dataset.name,
            extraction_mode=dataset.extraction_mode,
            retention_policy=dataset.retention_policy,
            description=dataset.description,
        )

    def get_partitions(
        self,
        report_id: int,
        start_key: str | None,
        end_key: str | None,
    ) -> list[PartitionInfo]:
        statement = select(DatasetPartition).where(
            DatasetPartition.report_id == report_id
        )
        if start_key and end_key:
            statement = statement.where(
                DatasetPartition.partition_key >= start_key,
                DatasetPartition.partition_key <= end_key,
            )
        partitions = self._session.scalars(
            statement.order_by(DatasetPartition.partition_key)
        ).all()
        return [
            PartitionInfo(
                report_id=partition.report_id,
                partition_key=partition.partition_key,
                artifact_path=partition.artifact_path,
                row_count=partition.row_count,
                source_bytes=partition.source_bytes,
                artifact_bytes=partition.artifact_bytes,
                schema_json=partition.schema_json,
            )
            for partition in partitions
        ]

    @staticmethod
    def _run_summary(run: ExtractionRun, report_name: str) -> RunSummary:
        return RunSummary(
            run_id=run.run_id,
            report_id=run.report_id,
            report_name=report_name,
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
