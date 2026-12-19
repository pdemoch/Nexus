import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol

from app.modules.bronze.application.partitioning import (
    iter_partition_dates_alternating,
    partition_key_for_date,
)


@dataclass(frozen=True)
class DatasetForQueue:
    report_id: int
    name: str
    extraction_mode: str
    retention_policy: str


@dataclass(frozen=True)
class QueuedPartition:
    partition_key: str
    extraction_date: date | None


@dataclass(frozen=True)
class QueuedRun:
    run_id: str
    report_id: int
    report_name: str
    requested_start: date | None
    requested_end: date | None
    snapshot_date: date | None
    created_at: datetime
    progress_total: int
    partitions: list[QueuedPartition]


@dataclass(frozen=True)
class RunSummary:
    run_id: str
    report_id: int
    report_name: str
    status: str
    requested_start: date | None
    requested_end: date | None
    snapshot_date: date | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    progress_current: int
    progress_total: int
    row_count: int
    source_bytes: int
    artifact_bytes: int
    schema_json: dict | None
    artifact_paths: list | None
    error_message: str | None


@dataclass(frozen=True)
class PartitionTaskCompletion:
    run_status: str | None
    duration_seconds: float | None
    replaced_artifact_path: str | None


class RunQueueRepository(Protocol):
    def get_active_datasets(self, report_ids: list[int]) -> list[DatasetForQueue]: ...

    def get_active_report_ids(self, report_ids: list[int]) -> set[int]: ...

    def enqueue(self, runs: list[QueuedRun]) -> list[RunSummary]: ...

    def list_runs(self, limit: int) -> list[RunSummary]: ...


class QueueUnavailable(Exception):
    pass


class InvalidRunSelection(Exception):
    pass


class RunConflict(Exception):
    pass


class RunQueueService:
    def __init__(
        self,
        repository: RunQueueRepository,
        token_configured: bool,
        today: date,
    ) -> None:
        self._repository = repository
        self._token_configured = token_configured
        self._today = today

    def enqueue(
        self,
        report_ids: list[int],
        start_date: date | None,
        end_date: date | None,
    ) -> list[RunSummary]:
        if not self._token_configured:
            raise QueueUnavailable(
                "Configure GOBI_TOKEN no .env local antes de enfileirar extrações."
            )

        selected_ids = list(dict.fromkeys(report_ids))
        datasets = self._repository.get_active_datasets(selected_ids)
        dataset_by_id = {dataset.report_id: dataset for dataset in datasets}
        unknown_ids = sorted(set(selected_ids) - set(dataset_by_id))
        if unknown_ids:
            raise InvalidRunSelection(f"Reports não cadastrados: {unknown_ids}")

        dated_reports = [
            report_id
            for report_id in selected_ids
            if dataset_by_id[report_id].extraction_mode == "date"
        ]
        if dated_reports and (start_date is None or end_date is None):
            raise InvalidRunSelection(
                f"Informe o período para os reports: {dated_reports}"
            )
        if start_date and end_date and start_date > end_date:
            raise InvalidRunSelection(
                "A data inicial deve ser anterior ou igual à data final."
            )
        if end_date and end_date > self._today:
            raise InvalidRunSelection("A data final não pode estar no futuro.")

        busy_report_ids = self._repository.get_active_report_ids(selected_ids)
        if busy_report_ids:
            raise RunConflict(
                "Já existe uma execução pendente ou ativa para: "
                f"{sorted(busy_report_ids)}"
            )

        created_at = datetime.now(timezone.utc)
        new_runs = []
        for sequence, report_id in enumerate(selected_ids):
            dataset = dataset_by_id[report_id]
            is_dated = dataset.extraction_mode == "date"
            if is_dated and start_date and end_date:
                partitions = [
                    QueuedPartition(
                        partition_key=partition_key_for_date(partition_date),
                        extraction_date=partition_date,
                    )
                    for partition_date in iter_partition_dates_alternating(
                        start_date,
                        end_date,
                    )
                ]
            else:
                snapshot_date = self._today
                partition_key = (
                    snapshot_date.isoformat()
                    if dataset.retention_policy == "daily_history"
                    else "current"
                )
                partitions = [
                    QueuedPartition(
                        partition_key=partition_key,
                        extraction_date=None,
                    )
                ]
            new_runs.append(
                QueuedRun(
                    run_id=str(uuid.uuid4()),
                    report_id=report_id,
                    report_name=dataset.name,
                    requested_start=start_date if is_dated else None,
                    requested_end=end_date if is_dated else None,
                    snapshot_date=None if is_dated else self._today,
                    created_at=created_at + timedelta(microseconds=sequence),
                    progress_total=len(partitions),
                    partitions=partitions,
                )
            )

        return self._repository.enqueue(new_runs)

    def list_runs(self, limit: int) -> list[RunSummary]:
        return self._repository.list_runs(limit)
