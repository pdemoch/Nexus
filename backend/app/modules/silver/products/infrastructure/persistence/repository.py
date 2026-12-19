from datetime import datetime
from typing import Any, Iterator

from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.database import SessionLocal
from app.models import (
    DatasetPartition,
    ExtractionRun,
    SilverProduct,
    SilverProductCatalogLoad,
)
from app.modules.silver.products.application.materializer import (
    PRODUCT_CATALOG_REPORT_ID,
    ProductCatalogMaterializationError,
    ProductCatalogLoadRecord,
    ProductCatalogRowStats,
    ProductCatalogStatus,
    ProductCatalogSource,
)


class SqlAlchemyProductCatalogRepository:
    BATCH_SIZE = 1000

    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def get_current_source(self) -> ProductCatalogSource:
        with self._session_factory() as session:
            row = session.execute(
                select(DatasetPartition, ExtractionRun)
                .join(
                    ExtractionRun,
                    DatasetPartition.source_run_id == ExtractionRun.run_id,
                )
                .where(
                    DatasetPartition.report_id == PRODUCT_CATALOG_REPORT_ID,
                    DatasetPartition.partition_key == "current",
                )
            ).one_or_none()

        if row is None:
            raise ProductCatalogMaterializationError(
                "O snapshot atual do cadastro 152 ainda não foi extraído."
            )
        partition, run = row
        if (
            partition.source_run_id != run.run_id
            or run.report_id != PRODUCT_CATALOG_REPORT_ID
            or run.status != "completed"
            or run.started_at is None
            or run.completed_at is None
        ):
            raise ProductCatalogMaterializationError(
                "O snapshot atual do cadastro 152 não possui uma execução "
                "concluída e válida."
            )
        if partition.row_count < 0:
            raise ProductCatalogMaterializationError(
                "A contagem de linhas do cadastro 152 é inválida."
            )
        return ProductCatalogSource(
            artifact_path=partition.artifact_path,
            row_count=partition.row_count,
            source_run_id=run.run_id,
            source_started_at=run.started_at,
            source_completed_at=run.completed_at,
        )

    def get_status(self) -> ProductCatalogStatus:
        with self._session_factory() as session:
            bronze = session.execute(
                select(DatasetPartition, ExtractionRun)
                .outerjoin(
                    ExtractionRun,
                    DatasetPartition.source_run_id == ExtractionRun.run_id,
                )
                .where(
                    DatasetPartition.report_id == PRODUCT_CATALOG_REPORT_ID,
                    DatasetPartition.partition_key == "current",
                )
            ).one_or_none()
        bronze_run_id = None
        bronze_status = None
        bronze_row_count = 0
        if bronze is not None:
            partition, run = bronze
            bronze_run_id = partition.source_run_id
            bronze_row_count = partition.row_count
            bronze_status = run.status if run is not None else None
        with self._session_factory() as session:
            silver_product_count = (
                int(
                    session.scalar(
                        select(func.count())
                        .select_from(SilverProduct)
                        .where(SilverProduct.source_run_id == bronze_run_id)
                    )
                    or 0
                )
                if bronze_run_id is not None
                else 0
            )
            load = (
                session.get(SilverProductCatalogLoad, bronze_run_id)
                if bronze_run_id is not None
                else None
            )
        silver_run_id = (
            bronze_run_id if load is not None else None
        )
        silver_is_current = (
            bronze_status == "completed"
            and bronze_run_id is not None
            and load is not None
            and load.source_row_count == bronze_row_count
            and load.product_count == silver_product_count
        )
        return ProductCatalogStatus(
            bronze_run_id=bronze_run_id,
            bronze_status=bronze_status,
            bronze_row_count=bronze_row_count,
            silver_run_id=silver_run_id,
            silver_product_count=silver_product_count,
            silver_duplicate_row_count=(
                load.duplicate_row_count if load is not None else 0
            ),
            silver_conflicting_product_count=(
                load.conflicting_product_count if load is not None else 0
            ),
            silver_is_current=silver_is_current,
        )

    def get_snapshot_row_count(self, source_run_id: str) -> int:
        with self._session_factory() as session:
            return int(
                session.scalar(
                    select(func.count())
                    .select_from(SilverProduct)
                    .where(SilverProduct.source_run_id == source_run_id)
                )
                or 0
            )

    def get_snapshot_load(
        self,
        source_run_id: str,
    ) -> ProductCatalogLoadRecord | None:
        with self._session_factory() as session:
            load = session.get(SilverProductCatalogLoad, source_run_id)
            if load is None:
                return None
            return ProductCatalogLoadRecord(
                source_row_count=load.source_row_count,
                product_count=load.product_count,
                duplicate_row_count=load.duplicate_row_count,
                conflicting_product_count=load.conflicting_product_count,
            )

    def insert_snapshot(
        self,
        source: ProductCatalogSource,
        rows: Iterator[dict[str, Any]],
        stats: ProductCatalogRowStats,
        materialized_at: datetime,
    ) -> int:
        row_count = 0
        try:
            with self._session_factory.begin() as session:
                batch = []
                for row in rows:
                    batch.append(row)
                    row_count += 1
                    if len(batch) == self.BATCH_SIZE:
                        session.execute(insert(SilverProduct), batch)
                        batch.clear()
                if batch:
                    session.execute(insert(SilverProduct), batch)

                if (
                    stats.source_row_count != source.row_count
                    or row_count != stats.product_count
                ):
                    raise ProductCatalogMaterializationError(
                        f"Report {PRODUCT_CATALOG_REPORT_ID}: a origem declara "
                        f"{source.row_count} registros; lidos "
                        f"{stats.source_row_count}, com {row_count} produtos únicos."
                    )
                session.add(
                    SilverProductCatalogLoad(
                        source_run_id=source.source_run_id,
                        source_row_count=stats.source_row_count,
                        product_count=row_count,
                        duplicate_row_count=stats.duplicate_row_count,
                        conflicting_product_count=(
                            stats.conflicting_product_count
                        ),
                        materialized_at=materialized_at,
                    )
                )
        except IntegrityError as error:
            raise ProductCatalogMaterializationError(
                f"Report {PRODUCT_CATALOG_REPORT_ID}: o snapshot contém códigos "
                "de produto duplicados ou inválidos."
            ) from error
        return row_count
