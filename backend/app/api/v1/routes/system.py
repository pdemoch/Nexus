import asyncio
import json
import logging
import math
import shutil
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.settings import business_today, settings
from app.models import Dataset, DatasetPartition, ExtractionRun
from app.modules.operations.application.refresh_policy import rolling_refresh_window

router = APIRouter(prefix="/api/v1", tags=["system"])
logger = logging.getLogger(__name__)


class GobiRequestMetric(BaseModel):
    report_id: int
    outcome: str
    http_status_code: str
    requests: float


class BronzeRowsRate(BaseModel):
    report_id: int
    rows_per_second: float


class ExtractionMetrics(BaseModel):
    measured_at: datetime
    window_seconds: int
    expected_refresh_seconds: int
    gobi_requests: list[GobiRequestMetric]
    bronze_rows_per_second: list[BronzeRowsRate]


def read_disk_free_bytes() -> int:
    data_path = settings.data_dir
    while not data_path.exists():
        data_path = data_path.parent
    return shutil.disk_usage(data_path).free


async def _query_prometheus(
    client: httpx.AsyncClient,
    query: str,
) -> list[dict[str, object]]:
    response = await client.get("/api/v1/query", params={"query": query})
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise HTTPException(
            status_code=502,
            detail="Prometheus não conseguiu calcular as métricas da extração.",
        )
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("resultType") != "vector":
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou um formato inesperado para as métricas.",
        )
    result = data.get("result")
    if not isinstance(result, list):
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou um formato inesperado para as métricas.",
        )
    return result


def _read_vector_value(
    item: dict[str, object],
    required_labels: tuple[str, ...],
) -> tuple[dict[str, str], float]:
    metric = item.get("metric")
    sample = item.get("value")
    if not isinstance(metric, dict) or not isinstance(sample, list) or len(sample) != 2:
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou uma amostra de métrica inválida.",
        )
    labels = {
        key: str(value)
        for key, value in metric.items()
        if isinstance(key, str) and isinstance(value, (str, int, float))
    }
    if any(label not in labels for label in required_labels):
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou labels incompletos para as métricas.",
        )
    try:
        value = float(sample[1])
        for label in required_labels:
            if label == "report_id":
                int(labels[label])
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou valores inválidos para as métricas.",
        ) from error
    if not math.isfinite(value):
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou um valor não finito para as métricas.",
        )
    return labels, value


def read_bronze_state() -> dict[str, int | float]:
    with SessionLocal() as db:
        run_counts = db.execute(
            select(ExtractionRun.status, func.count())
            .where(ExtractionRun.status.in_(("queued", "running")))
            .group_by(ExtractionRun.status)
        ).all()
        runs_by_status = {status: int(count) for status, count in run_counts}
        oldest_queued_at = db.scalar(
            select(func.min(ExtractionRun.created_at)).where(
                ExtractionRun.status == "queued"
            )
        )
        stored_rows = db.scalar(
            select(func.coalesce(func.sum(DatasetPartition.row_count), 0))
        )
        artifact_bytes = db.scalar(
            select(func.coalesce(func.sum(DatasetPartition.artifact_bytes), 0))
        )
        database_bytes = None
        if db.get_bind().dialect.name == "postgresql":
            database_bytes = db.scalar(
                text("SELECT pg_database_size(current_database())")
            )

    oldest_queued_age_seconds = 0.0
    if oldest_queued_at is not None:
        if oldest_queued_at.tzinfo is None:
            oldest_queued_at = oldest_queued_at.replace(tzinfo=timezone.utc)
        oldest_queued_age_seconds = max(
            0.0,
            (datetime.now(timezone.utc) - oldest_queued_at).total_seconds(),
        )

    state = {
        "artifact_bytes": int(artifact_bytes or 0),
        "disk_free_bytes": read_disk_free_bytes(),
        "active_runs": runs_by_status.get("queued", 0)
        + runs_by_status.get("running", 0),
        "queued_runs": runs_by_status.get("queued", 0),
        "running_runs": runs_by_status.get("running", 0),
        "oldest_queued_age_seconds": oldest_queued_age_seconds,
        "stored_rows": int(stored_rows or 0),
        "configured_workers": settings.worker_replicas,
        "pipeline_refresh_seconds": settings.pipeline_refresh_seconds,
    }
    if database_bytes is not None:
        state["database_bytes"] = int(database_bytes)
    return state


def read_bronze_freshness() -> dict[int, float]:
    with SessionLocal() as db:
        latest_successes = db.execute(
            select(Dataset.report_id, func.max(ExtractionRun.completed_at))
            .outerjoin(
                ExtractionRun,
                (ExtractionRun.report_id == Dataset.report_id)
                & (ExtractionRun.status == "completed"),
            )
            .where(Dataset.active.is_(True))
            .group_by(Dataset.report_id)
        ).all()
    freshness = {}
    for report_id, completed_at in latest_successes:
        if completed_at is None:
            freshness[int(report_id)] = 0.0
            continue
        if completed_at.tzinfo is None:
            completed_at = completed_at.replace(tzinfo=timezone.utc)
        freshness[int(report_id)] = completed_at.timestamp()
    return freshness


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
        "gobi_token_configured": bool(settings.gobi_token),
    }


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    run_counts = db.execute(
        select(ExtractionRun.status, func.count())
        .where(ExtractionRun.status.in_(("queued", "running")))
        .group_by(ExtractionRun.status)
    ).all()
    runs_by_status = {status: int(count) for status, count in run_counts}
    stored_rows = db.scalar(
        select(func.coalesce(func.sum(DatasetPartition.row_count), 0))
    )
    completed_runs = db.scalar(
        select(func.count()).select_from(ExtractionRun).where(
            ExtractionRun.status == "completed"
        )
    )

    database_bytes = None
    if db.get_bind().dialect.name == "postgresql":
        database_bytes = db.scalar(
            text("SELECT pg_database_size(current_database())")
        )

    today = business_today()
    window_start, window_end = rolling_refresh_window(today)
    queued_runs = runs_by_status.get("queued", 0)
    running_runs = runs_by_status.get("running", 0)
    return {
        "database_bytes": database_bytes,
        "disk_free_bytes": read_disk_free_bytes(),
        "raw_storage_bytes": db.scalar(
            select(func.coalesce(func.sum(DatasetPartition.artifact_bytes), 0))
        ),
        "active_runs": queued_runs + running_runs,
        "queued_runs": queued_runs,
        "running_runs": running_runs,
        "completed_runs": completed_runs or 0,
        "stored_rows": stored_rows or 0,
        "configured_workers": settings.worker_replicas,
        "pipeline_refresh_seconds": settings.pipeline_refresh_seconds,
        "refresh_window_start": window_start.isoformat(),
        "refresh_window_end": window_end.isoformat(),
        "gobi_token_configured": bool(settings.gobi_token),
        "measured_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/extraction-metrics", response_model=ExtractionMetrics)
async def get_extraction_metrics():
    queries = {
        "gobi_requests": (
            "sum by (report_id, outcome, http_status_code) "
            "(increase(nexus2_gobi_requests_total[5m]))"
        ),
        "bronze_rows_per_second": (
            "sum by (report_id) (rate(nexus2_bronze_rows_total[5m]))"
        ),
    }
    try:
        async with httpx.AsyncClient(
            base_url=settings.prometheus_url,
            timeout=3.0,
        ) as client:
            gobi_result, bronze_result = await asyncio.gather(
                *(
                    _query_prometheus(client, query)
                    for query in queries.values()
                )
            )
    except httpx.TimeoutException as error:
        logger.warning("Prometheus extraction metrics timed out: %s", error)
        raise HTTPException(
            status_code=503,
            detail="Prometheus demorou para responder. O estado das execuções continua disponível.",
        ) from error
    except httpx.HTTPError as error:
        logger.warning("Prometheus extraction metrics unavailable: %s", error)
        raise HTTPException(
            status_code=503,
            detail="Telemetria Prometheus indisponível. O estado das execuções continua disponível.",
        ) from error
    except json.JSONDecodeError as error:
        logger.warning("Prometheus returned invalid JSON: %s", error)
        raise HTTPException(
            status_code=502,
            detail="Prometheus retornou uma resposta inválida.",
        ) from error

    gobi_requests = []
    for item in gobi_result:
        labels, requests = _read_vector_value(
            item,
            ("report_id", "outcome", "http_status_code"),
        )
        gobi_requests.append(
            GobiRequestMetric(
                report_id=int(labels["report_id"]),
                outcome=labels["outcome"],
                http_status_code=labels["http_status_code"],
                requests=requests,
            )
        )

    bronze_rows_per_second = []
    for item in bronze_result:
        labels, rows_per_second = _read_vector_value(item, ("report_id",))
        bronze_rows_per_second.append(
            BronzeRowsRate(
                report_id=int(labels["report_id"]),
                rows_per_second=rows_per_second,
            )
        )

    return ExtractionMetrics(
        measured_at=datetime.now(timezone.utc),
        window_seconds=300,
        expected_refresh_seconds=30,
        gobi_requests=gobi_requests,
        bronze_rows_per_second=bronze_rows_per_second,
    )
