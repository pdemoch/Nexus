from datetime import date
from typing import Any, Iterator

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import sessionmaker

from app.modules.silver.sales.site_sales.application.materializer import (
    SITE_SALES_REPORT_ID,
    SiteSalesSilverMaterializationError,
    SiteSalesSourcePartition,
)
from app.core.database import SessionLocal
from app.models import DatasetPartition, ExtractionRun, SiteSalesRecord


class SqlAlchemySiteSalesSilverRepository:
    BATCH_SIZE = 1000

    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def list_partitions(self) -> list[SiteSalesSourcePartition]:
        with self._session_factory() as session:
            rows = session.execute(
                select(DatasetPartition, ExtractionRun)
                .outerjoin(
                    ExtractionRun,
                    DatasetPartition.source_run_id == ExtractionRun.run_id,
                )
                .where(DatasetPartition.report_id == SITE_SALES_REPORT_ID)
                .order_by(DatasetPartition.partition_key)
            ).all()

        partitions = []
        for stored_partition, run in rows:
            if stored_partition.source_run_id is None or run is None:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{stored_partition.partition_key}: linhagem do run ausente."
                )
            if run.report_id != SITE_SALES_REPORT_ID:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{stored_partition.partition_key}: run de origem incompatível."
                )
            if (
                run.status != "completed"
                or run.started_at is None
                or run.completed_at is None
            ):
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{stored_partition.partition_key}: o run de origem não foi "
                    "concluído com sucesso."
                )
            try:
                partition_date = date.fromisoformat(stored_partition.partition_key)
            except ValueError as error:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}: chave de partição inválida "
                    f"({stored_partition.partition_key})."
                ) from error
            partitions.append(
                SiteSalesSourcePartition(
                    partition_key=stored_partition.partition_key,
                    partition_date=partition_date,
                    artifact_path=stored_partition.artifact_path,
                    row_count=stored_partition.row_count,
                    source_run_id=run.run_id,
                    source_started_at=run.started_at,
                    source_completed_at=run.completed_at,
                )
            )
        return partitions

    def replace_partition(
        self,
        partition: SiteSalesSourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int:
        if partition.row_count < 0:
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, partição "
                f"{partition.partition_key}: contagem de origem inválida."
            )

        row_count = 0
        with self._session_factory.begin() as session:
            session.execute(
                delete(SiteSalesRecord).where(
                    SiteSalesRecord.emission_date == partition.partition_date
                )
            )
            batch = []
            for row in rows:
                batch.append(row)
                row_count += 1
                if len(batch) == self.BATCH_SIZE:
                    session.execute(insert(SiteSalesRecord), batch)
                    batch.clear()
            if batch:
                session.execute(insert(SiteSalesRecord), batch)

            if row_count != partition.row_count:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{partition.partition_key}: origem declara "
                    f"{partition.row_count} registros, mas foram lidos {row_count}."
                )
        return row_count
