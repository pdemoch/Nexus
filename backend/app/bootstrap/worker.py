import logging
import os
import socket
import time

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.settings import settings
from app.core.telemetry import configure_telemetry
from app.modules.bronze.application.extraction_worker import ExtractionWorker
from app.modules.bronze.infrastructure.gobi.extractor import GobiExtractor
from app.modules.bronze.infrastructure.persistence.extraction_run_repository import (
    SqlAlchemyExtractionRunRepository,
)
from app.modules.bronze.infrastructure.persistence.padronizacao_import_repository import (
    SqlAlchemyPadronizacaoImportRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_writer import (
    JsonlArtifactWriter,
)
from app.modules.bronze.infrastructure.storage.orphaned_artifact_collector import (
    BronzeOrphanedArtifactCollector,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"
ARTIFACT_CLEANUP_LOCK_KEY = 0x4E5832434C


def main() -> None:
    configure_telemetry("nexus2-worker")
    repository = SqlAlchemyExtractionRunRepository()
    padronizacao_repository = SqlAlchemyPadronizacaoImportRepository()
    worker = ExtractionWorker(
        repository=repository,
        extractor_factory=GobiExtractor,
        token=settings.gobi_token,
        stale_minutes=settings.worker_stale_minutes,
        worker_id=WORKER_ID,
        artifact_remover=JsonlArtifactWriter.remove_artifact,
    )
    artifact_collector = BronzeOrphanedArtifactCollector(settings.data_dir)

    def collect_orphaned_artifacts() -> None:
        with SessionLocal.begin() as lock_session:
            acquired = lock_session.scalar(
                select(
                    func.pg_try_advisory_xact_lock(
                        ARTIFACT_CLEANUP_LOCK_KEY
                    )
                )
            )
            if not acquired:
                logger.info(
                    "Coleta de artefatos ignorada: outra réplica já está "
                    "executando a coleta."
                )
                return

            started_at = time.monotonic()
            include_reference_artifacts = (
                padronizacao_repository.has_import_schema()
            )
            referenced_paths = repository.list_referenced_artifact_paths()
            if include_reference_artifacts:
                referenced_paths |= padronizacao_repository.list_artifact_paths()
            else:
                logger.warning(
                    "Coleta de planilhas Bronze ignorada até aplicar "
                    "a migration 0014_bronze_padronizacao."
                )
            removed_count = artifact_collector.collect(
                referenced_paths=referenced_paths,
                active_artifact_ids=repository.list_active_artifact_ids(),
                include_reference_artifacts=include_reference_artifacts,
            )
            logger.info(
                "Coleta de artefatos concluída: removidos=%s duração=%.1fs",
                removed_count,
                time.monotonic() - started_at,
            )

    worker.recover_stale_tasks()
    collect_orphaned_artifacts()
    logger.info("Worker Nexus2 iniciado: %s", WORKER_ID)
    next_cleanup = time.monotonic() + 3600
    next_stale_recovery = time.monotonic() + 300
    while True:
        now = time.monotonic()
        if now >= next_cleanup:
            collect_orphaned_artifacts()
            next_cleanup = now + 3600
        if now >= next_stale_recovery:
            worker.recover_stale_tasks()
            next_stale_recovery = now + 300
        task = worker.claim_next_task()
        if task is None:
            time.sleep(settings.worker_poll_seconds)
            continue
        worker.execute(task)


if __name__ == "__main__":
    main()
