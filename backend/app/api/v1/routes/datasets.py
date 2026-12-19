from datetime import date
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from app.api.v1.dependencies import get_dataset_query_service
from app.api.v1.serializers import (
    dataset_overview,
    partition_catalog,
    preview_page,
)
from app.modules.bronze.application.datasets import (
    ArtifactSchemaMismatch,
    ArtifactUnavailable,
    DatasetNotFound,
    DatasetQueryService,
    EmptyDatasetExport,
    ExcelCellTooLong,
    InvalidPartitionSelection,
    TooManyExportColumns,
)

router = APIRouter(prefix="/api/v1", tags=["datasets"])


def _raise_dataset_http_error(error: Exception) -> NoReturn:
    if isinstance(error, (DatasetNotFound, EmptyDatasetExport)):
        status_code = 404
    elif isinstance(
        error,
        (InvalidPartitionSelection, TooManyExportColumns, ExcelCellTooLong),
    ):
        status_code = 422
    elif isinstance(error, (ArtifactUnavailable, ArtifactSchemaMismatch)):
        status_code = 500
    else:
        raise error
    raise HTTPException(status_code=status_code, detail=str(error)) from error


@router.get("/datasets")
def list_datasets(
    service: DatasetQueryService = Depends(get_dataset_query_service),
):
    return [dataset_overview(dataset) for dataset in service.list_datasets()]


@router.get("/datasets/{report_id}/partitions")
def list_dataset_partitions(
    report_id: int,
    service: DatasetQueryService = Depends(get_dataset_query_service),
):
    try:
        catalog = service.list_partitions(report_id)
    except DatasetNotFound as error:
        _raise_dataset_http_error(error)
    return partition_catalog(catalog)


@router.get("/datasets/{report_id}/rows")
def preview_dataset_rows(
    report_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    service: DatasetQueryService = Depends(get_dataset_query_service),
):
    try:
        page = service.preview(
            report_id=report_id,
            start_date=start_date,
            end_date=end_date,
            offset=offset,
            limit=limit,
        )
    except (
        DatasetNotFound,
        InvalidPartitionSelection,
        ArtifactUnavailable,
    ) as error:
        _raise_dataset_http_error(error)
    return preview_page(page)


@router.get("/datasets/{report_id}/export.xlsx")
def export_dataset_xlsx(
    report_id: int,
    start_date: date | None = None,
    end_date: date | None = None,
    service: DatasetQueryService = Depends(get_dataset_query_service),
):
    try:
        artifact = service.export(
            report_id=report_id,
            start_date=start_date,
            end_date=end_date,
        )
    except (
        DatasetNotFound,
        InvalidPartitionSelection,
        EmptyDatasetExport,
        TooManyExportColumns,
        ArtifactUnavailable,
        ArtifactSchemaMismatch,
        ExcelCellTooLong,
    ) as error:
        _raise_dataset_http_error(error)

    return FileResponse(
        artifact.path,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        filename=artifact.filename,
        background=BackgroundTask(artifact.path.unlink, missing_ok=True),
    )
