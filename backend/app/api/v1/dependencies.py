from fastapi import Depends
from sqlalchemy.orm import Session

from app.modules.bronze.application.datasets import DatasetQueryService
from app.modules.bronze.application.run_queue import RunQueueService
from app.modules.bronze.application.padronizacao_import import (
    PadronizacaoWorkbookImportService,
)
from app.core.database import get_db
from app.modules.bronze.infrastructure.export.excel_exporter import StreamingExcelExporter
from app.modules.bronze.infrastructure.persistence.dataset_repository import (
    SqlAlchemyDatasetRepository,
)
from app.modules.bronze.infrastructure.persistence.run_queue_repository import (
    SqlAlchemyRunQueueRepository,
)
from app.modules.bronze.infrastructure.persistence.padronizacao_import_repository import (
    SqlAlchemyPadronizacaoImportRepository,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)
from app.core.settings import business_today, settings
from app.modules.silver.products.application.materializer import (
    ProductCatalogSilverMaterializer,
)
from app.modules.silver.products.infrastructure.persistence.repository import (
    SqlAlchemyProductCatalogRepository,
)


def get_dataset_query_service(
    db: Session = Depends(get_db),
) -> DatasetQueryService:
    artifact_reader = LocalJsonlArtifactReader(settings.data_dir)
    return DatasetQueryService(
        repository=SqlAlchemyDatasetRepository(db),
        artifact_reader=artifact_reader,
        excel_exporter=StreamingExcelExporter(artifact_reader),
    )


def get_run_queue_service(db: Session = Depends(get_db)) -> RunQueueService:
    return RunQueueService(
        repository=SqlAlchemyRunQueueRepository(db),
        token_configured=bool(settings.gobi_token),
        today=business_today(),
    )


def get_product_catalog_repository() -> SqlAlchemyProductCatalogRepository:
    return SqlAlchemyProductCatalogRepository()


def get_product_catalog_materializer() -> ProductCatalogSilverMaterializer:
    return ProductCatalogSilverMaterializer(
        repository=SqlAlchemyProductCatalogRepository(),
        artifact_reader=LocalJsonlArtifactReader(
            settings.data_dir,
            exact_numbers=True,
        ),
    )


def get_padronizacao_import_service() -> PadronizacaoWorkbookImportService:
    return PadronizacaoWorkbookImportService(
        repository=SqlAlchemyPadronizacaoImportRepository(),
        data_dir=settings.data_dir,
    )
