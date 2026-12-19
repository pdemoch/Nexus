from datetime import date, datetime
from typing import Protocol

from app.models import ExtractionPartitionComparison
from app.modules.bronze.application.datasets import (
    DatasetOverview,
    PartitionCatalog,
    PreviewPage,
)


class RunSummaryFields(Protocol):
    run_id: str
    report_id: int
    requested_start: date | None
    requested_end: date | None
    snapshot_date: date | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    status: str
    progress_current: int
    progress_total: int
    row_count: int
    source_bytes: int
    artifact_bytes: int
    schema_json: dict | None
    artifact_paths: list | None
    error_message: str | None


def iso_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def run_summary(run: RunSummaryFields, report_name: str) -> dict:
    return {
        "run_id": run.run_id,
        "report_id": run.report_id,
        "report_name": report_name,
        "status": run.status,
        "start_date": run.requested_start.isoformat() if run.requested_start else None,
        "end_date": run.requested_end.isoformat() if run.requested_end else None,
        "snapshot_date": run.snapshot_date.isoformat() if run.snapshot_date else None,
        "created_at": run.created_at.isoformat(),
        "started_at": iso_datetime(run.started_at),
        "completed_at": iso_datetime(run.completed_at),
        "progress_current": run.progress_current,
        "progress_total": run.progress_total,
        "row_count": run.row_count,
        "source_bytes": run.source_bytes,
        "artifact_bytes": run.artifact_bytes,
        "schema": run.schema_json,
        "artifact_paths": run.artifact_paths,
        "error_message": run.error_message,
    }


def dataset_overview(dataset: DatasetOverview) -> dict:
    return {
        "report_id": dataset.report_id,
        "name": dataset.name,
        "extraction_mode": dataset.extraction_mode,
        "retention_policy": dataset.retention_policy,
        "description": dataset.description,
        "stored_rows": dataset.stored_rows,
        "stored_bytes": dataset.stored_bytes,
        "latest_run": (
            run_summary(dataset.latest_run, dataset.name)
            if dataset.latest_run
            else None
        ),
    }


def partition_catalog(catalog: PartitionCatalog) -> dict:
    return {
        "report_id": catalog.report_id,
        "report_name": catalog.report_name,
        "extraction_mode": catalog.extraction_mode,
        "retention_policy": catalog.retention_policy,
        "partition_count": catalog.partition_count,
        "total_rows": catalog.total_rows,
        "oldest_date": catalog.oldest_date,
        "newest_date": catalog.newest_date,
        "columns": catalog.columns,
        "partitions": [
            {
                "partition_key": partition.partition_key,
                "row_count": partition.row_count,
                "artifact_bytes": partition.artifact_bytes,
            }
            for partition in catalog.partitions
        ],
    }


def partition_comparison(item: ExtractionPartitionComparison) -> dict:
    return {
        "partition_key": item.partition_key,
        "status": item.change_status,
        "previous_run_id": item.previous_source_run_id,
        "previous_rows": item.previous_row_count,
        "current_rows": item.row_count,
        "row_count_delta": (
            item.row_count - item.previous_row_count
            if item.previous_row_count is not None
            else None
        ),
        "previous_source_bytes": item.previous_source_bytes,
        "current_source_bytes": item.source_bytes,
        "source_bytes_delta": (
            item.source_bytes - item.previous_source_bytes
            if item.previous_source_bytes is not None
            else None
        ),
        "previous_artifact_bytes": item.previous_artifact_bytes,
        "current_artifact_bytes": item.artifact_bytes,
        "artifact_bytes_delta": (
            item.artifact_bytes - item.previous_artifact_bytes
            if item.previous_artifact_bytes is not None
            else None
        ),
        "previous_sha256": item.previous_sha256,
        "current_sha256": item.content_sha256,
    }


def preview_page(page: PreviewPage) -> dict:
    return {
        "report_id": page.report_id,
        "report_name": page.report_name,
        "start_date": page.start_date,
        "end_date": page.end_date,
        "total_rows": page.total_rows,
        "offset": page.offset,
        "limit": page.limit,
        "columns": page.columns,
        "rows": [
            {
                "extraction_date": row.extraction_date,
                "data": row.data,
            }
            for row in page.rows
        ],
    }
