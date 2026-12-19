import logging

from app.modules.silver.inventory.application.materializer import InventorySilverMaterializer
from app.modules.silver.inventory.infrastructure.persistence.repository import (
    SqlAlchemyInventorySilverRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.core.settings import settings

logging.basicConfig(
    level="INFO",
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    materializer = InventorySilverMaterializer(
        repository=SqlAlchemyInventorySilverRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )
    results = materializer.materialize()
    for result in results:
        logger.info(
            "Silver materializado: report_id=%s partition=%s run_id=%s rows=%s",
            result.report_id,
            result.partition_key,
            result.source_run_id,
            result.row_count,
        )
    logger.info("Partições Silver materializadas: %s", len(results))


if __name__ == "__main__":
    main()
