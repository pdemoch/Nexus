import logging
from datetime import date, datetime

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.settings import settings
from app.core.telemetry import configure_telemetry
from app.models import ExtractionRun
from app.modules.bronze.application.datasets import ArtifactUnavailable
from app.modules.bronze.application.run_queue import RunQueueService
from app.modules.bronze.infrastructure.persistence.run_queue_repository import (
    SqlAlchemyRunQueueRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.modules.operations.application.snapshot_refresh_scheduler import (
    INVENTORY_REPORT_IDS,
    REPORT_IDS,
    SNAPSHOT_REPORT_IDS,
    SnapshotRefreshScheduler,
)
from app.modules.silver.inventory.application.materializer import (
    InventorySilverMaterializationError,
    InventorySilverMaterializer,
)
from app.modules.silver.inventory.infrastructure.persistence.repository import (
    SqlAlchemyInventorySilverRepository,
)

logging.basicConfig(
    level="INFO",
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


def enqueue_report(
    report_id: int,
    start_date: date | None,
    end_date: date | None,
    scheduled_date: date,
) -> str:
    with SessionLocal() as session:
        queue = RunQueueService(
            repository=SqlAlchemyRunQueueRepository(session),
            token_configured=bool(settings.gobi_token),
            today=scheduled_date,
        )
        runs = queue.enqueue([report_id], start_date, end_date)
        return runs[0].run_id


def refresh_inventory_silver() -> None:
    with SessionLocal() as session:
        active_run_id = session.scalar(
            select(ExtractionRun.run_id)
            .where(
                ExtractionRun.report_id.in_(INVENTORY_REPORT_IDS),
                ExtractionRun.status.in_(("queued", "running")),
            )
            .limit(1)
        )
    if active_run_id is not None:
        return

    materializer = InventorySilverMaterializer(
        repository=SqlAlchemyInventorySilverRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )
    try:
        results = materializer.materialize()
    except (ArtifactUnavailable, InventorySilverMaterializationError) as error:
        logger.error("Materialização Silver 624/625 falhou: %s", error)
        return

    for result in results:
        logger.info(
            "Silver materializado: report_id=%s partition=%s run_id=%s rows=%s",
            result.report_id,
            result.partition_key,
            result.source_run_id,
            result.row_count,
        )
    if results:
        logger.info("Partições Silver materializadas: %s", len(results))


def main() -> None:
    if not settings.pipeline_scheduler_enabled:
        logger.info("Scheduler desativado; extrações permanecem manuais.")
        return

    configure_telemetry("nexus2-snapshot-scheduler")
    logger.info(
        "Scheduler iniciado: reports=%s intervalo=%ss; snapshots=%s timezone=%s",
        REPORT_IDS,
        settings.pipeline_refresh_seconds,
        SNAPSHOT_REPORT_IDS,
        settings.timezone.key,
    )
    SnapshotRefreshScheduler(
        enqueue_report=enqueue_report,
        interval_seconds=settings.pipeline_refresh_seconds,
        now=lambda: datetime.now(settings.timezone),
        refresh_silver=refresh_inventory_silver,
    ).run_forever()


if __name__ == "__main__":
    main()
