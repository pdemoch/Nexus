import argparse
import logging
from datetime import date

from app.modules.silver.sales.orders.application.materializer import SalesOrderSilverMaterializer
from app.modules.silver.sales.orders.infrastructure.persistence.repository import (
    SqlAlchemySalesOrderSilverRepository,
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


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "Use o formato de data AAAA-MM-DD."
        ) from error


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Materializa partições Bronze do report 150 na Silver."
    )
    parser.add_argument(
        "--from-date",
        type=_parse_date,
        help="Inclui partições a partir desta data (AAAA-MM-DD).",
    )
    parser.add_argument(
        "--to-date",
        type=_parse_date,
        help="Inclui partições até esta data (AAAA-MM-DD).",
    )
    args = parser.parse_args()

    materializer = SalesOrderSilverMaterializer(
        repository=SqlAlchemySalesOrderSilverRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )
    results = materializer.materialize(args.from_date, args.to_date)
    for result in results:
        logger.info(
            "Silver 150 materializado: partition=%s run_id=%s rows=%s",
            result.partition_key,
            result.source_run_id,
            result.row_count,
        )
    logger.info("Partições Silver 150 materializadas: %s", len(results))


if __name__ == "__main__":
    main()
