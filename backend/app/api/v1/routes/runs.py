import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.dependencies import get_run_queue_service
from app.api.v1.serializers import partition_comparison, run_summary
from app.api.v1.schemas import RunCreate
from app.modules.bronze.application.run_queue import (
    InvalidRunSelection,
    QueueUnavailable,
    RunConflict,
    RunQueueService,
)
from app.core.database import get_db
from app.models import ExtractionPartitionComparison, ExtractionRun

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1", tags=["runs"])


@router.post("/runs", status_code=202)
def create_runs(
    payload: RunCreate,
    service: RunQueueService = Depends(get_run_queue_service),
):
    try:
        runs = service.enqueue(
            report_ids=payload.report_ids,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
    except QueueUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except InvalidRunSelection as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    logger.info(
        "Enfileiradas %d extrações: %s",
        len(runs),
        [run.report_id for run in runs],
    )
    return {
        "status": "queued",
        "runs": [run_summary(run, run.report_name) for run in runs],
    }


@router.get("/runs")
def list_runs(
    limit: int = Query(default=50, ge=1, le=200),
    service: RunQueueService = Depends(get_run_queue_service),
):
    return [
        run_summary(run, run.report_name)
        for run in service.list_runs(limit)
    ]


@router.get("/runs/{run_id}/partition-comparison")
def get_partition_comparison(
    run_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    run = db.get(ExtractionRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Execução não encontrada.")

    grouped = db.execute(
        select(
            ExtractionPartitionComparison.change_status,
            func.count(),
            func.sum(
                ExtractionPartitionComparison.row_count
                - ExtractionPartitionComparison.previous_row_count
            ),
            func.sum(
                ExtractionPartitionComparison.source_bytes
                - ExtractionPartitionComparison.previous_source_bytes
            ),
            func.sum(
                ExtractionPartitionComparison.artifact_bytes
                - ExtractionPartitionComparison.previous_artifact_bytes
            ),
        )
        .where(ExtractionPartitionComparison.run_id == run_id)
        .group_by(ExtractionPartitionComparison.change_status)
    ).all()
    counts = {
        "new": 0,
        "changed": 0,
        "unchanged": 0,
        "baseline_missing": 0,
    }
    row_count_delta = 0
    source_bytes_delta = 0
    artifact_bytes_delta = 0
    for status, count, rows_delta, source_delta, artifact_delta in grouped:
        counts[status] = int(count)
        row_count_delta += int(rows_delta or 0)
        source_bytes_delta += int(source_delta or 0)
        artifact_bytes_delta += int(artifact_delta or 0)

    items = db.scalars(
        select(ExtractionPartitionComparison)
        .where(ExtractionPartitionComparison.run_id == run_id)
        .order_by(ExtractionPartitionComparison.partition_key)
        .offset(offset)
        .limit(limit)
    ).all()
    return {
        "run_id": run.run_id,
        "report_id": run.report_id,
        "run_status": run.status,
        "summary": {
            "partitions_compared": sum(counts.values()),
            "new": counts["new"],
            "changed": counts["changed"],
            "unchanged": counts["unchanged"],
            "baseline_missing": counts["baseline_missing"],
            "row_count_delta": row_count_delta,
            "source_bytes_delta": source_bytes_delta,
            "artifact_bytes_delta": artifact_bytes_delta,
        },
        "offset": offset,
        "limit": limit,
        "partitions": [partition_comparison(item) for item in items],
    }
