import logging

from app.modules.silver.sales.site_sales.application.materializer import SiteSalesSilverMaterializer
from app.modules.silver.sales.site_sales.infrastructure.persistence.repository import (
    SqlAlchemySiteSalesSilverRepository,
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
    materializer = SiteSalesSilverMaterializer(
        repository=SqlAlchemySiteSalesSilverRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )
    results = materializer.materialize()
    for result in results:
        logger.info(
            "Silver 629 materializado: partition=%s run_id=%s rows=%s",
            result.partition_key,
            result.source_run_id,
            result.row_count,
        )
    logger.info("Partições Silver 629 materializadas: %s", len(results))


if __name__ == "__main__":
    main()
