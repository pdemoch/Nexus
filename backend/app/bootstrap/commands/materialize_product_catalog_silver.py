import logging

from app.core.settings import settings
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.modules.silver.products.application.materializer import (
    ProductCatalogSilverMaterializer,
)
from app.modules.silver.products.infrastructure.persistence.repository import (
    SqlAlchemyProductCatalogRepository,
)

logging.basicConfig(
    level="INFO",
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    materializer = ProductCatalogSilverMaterializer(
        repository=SqlAlchemyProductCatalogRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )
    result = materializer.materialize()
    logger.info(
        "Silver 152 materializado: run_id=%s rows=%s",
        result.source_run_id,
        result.row_count,
    )


if __name__ == "__main__":
    main()
