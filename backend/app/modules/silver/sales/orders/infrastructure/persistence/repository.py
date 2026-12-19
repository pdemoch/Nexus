from datetime import date, datetime, timezone
from typing import Any, Iterator

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import sessionmaker

from app.core.database import SessionLocal
from app.models import (
    DatasetPartition,
    ExtractionRun,
    SalesOrderLine,
    SilverPartitionMaterialization,
)
from app.modules.silver.sales.orders.application.materializer import (
    SALES_ORDER_MATERIALIZATION_VERSION,
    SALES_ORDER_REPORT_ID,
    SalesOrderSilverMaterializationError,
    SalesOrderSourcePartition,
)


class SqlAlchemySalesOrderSilverRepository:
    BATCH_SIZE = 1000

    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def list_partitions(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[SalesOrderSourcePartition]:
        with self._session_factory() as session:
            query = (
                select(DatasetPartition, ExtractionRun)
                .outerjoin(
                    ExtractionRun,
                    DatasetPartition.source_run_id == ExtractionRun.run_id,
                )
                .where(DatasetPartition.report_id == SALES_ORDER_REPORT_ID)
                .order_by(DatasetPartition.partition_key)
            )
            if start_date is not None:
                query = query.where(
                    DatasetPartition.partition_key >= start_date.isoformat()
                )
            if end_date is not None:
                query = query.where(
                    DatasetPartition.partition_key <= end_date.isoformat()
                )
            rows = session.execute(query).all()
            partitions = []
            for stored_partition, run in rows:
                if stored_partition.source_run_id is None or run is None:
                    raise SalesOrderSilverMaterializationError(
                        f"Report {SALES_ORDER_REPORT_ID}, partição "
                        f"{stored_partition.partition_key}: linhagem do run ausente."
                    )
                if run.report_id != SALES_ORDER_REPORT_ID:
                    raise SalesOrderSilverMaterializationError(
                        f"Report {SALES_ORDER_REPORT_ID}, partição "
                        f"{stored_partition.partition_key}: run de origem incompatível."
                    )
                if (
                    run.status != "completed"
                    or run.started_at is None
                    or run.completed_at is None
                ):
                    raise SalesOrderSilverMaterializationError(
                        f"Report {SALES_ORDER_REPORT_ID}, partição "
                        f"{stored_partition.partition_key}: o run de origem não foi "
                        "concluído com sucesso."
                    )
                if stored_partition.row_count < 0:
                    raise SalesOrderSilverMaterializationError(
                        f"Report {SALES_ORDER_REPORT_ID}, partição "
                        f"{stored_partition.partition_key}: contagem de origem inválida."
                    )
                try:
                    partition_date = date.fromisoformat(
                        stored_partition.partition_key
                    )
                except ValueError as error:
                    raise SalesOrderSilverMaterializationError(
                        f"Report {SALES_ORDER_REPORT_ID}: chave de partição inválida "
                        f"({stored_partition.partition_key})."
                    ) from error
                partitions.append(
                    SalesOrderSourcePartition(
                        partition_key=stored_partition.partition_key,
                        partition_date=partition_date,
                        artifact_path=stored_partition.artifact_path,
                        row_count=stored_partition.row_count,
                        source_run_id=run.run_id,
                        source_started_at=run.started_at,
                        source_completed_at=run.completed_at,
                    )
                )

            materializations = {
                materialization.partition_key: materialization
                for materialization in session.scalars(
                    select(SilverPartitionMaterialization).where(
                        SilverPartitionMaterialization.report_id
                        == SALES_ORDER_REPORT_ID
                    )
                )
            }

        pending_partitions = []
        for partition in partitions:
            materialization = materializations.get(partition.partition_key)
            if (
                materialization is None
                or materialization.source_run_id != partition.source_run_id
                or materialization.source_row_count != partition.row_count
                or materialization.output_row_count != partition.row_count
                or materialization.transformation_version
                != SALES_ORDER_MATERIALIZATION_VERSION
            ):
                pending_partitions.append(partition)
        return pending_partitions

    def replace_partition(
        self,
        partition: SalesOrderSourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int:
        if partition.row_count < 0:
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, partição "
                f"{partition.partition_key}: contagem de origem inválida."
            )

        row_count = 0
        with self._session_factory.begin() as session:
            current_source_partition = session.scalar(
                select(DatasetPartition)
                .where(
                    DatasetPartition.report_id == SALES_ORDER_REPORT_ID,
                    DatasetPartition.partition_key == partition.partition_key,
                )
                .with_for_update()
            )
            if (
                current_source_partition is None
                or current_source_partition.source_run_id != partition.source_run_id
                or current_source_partition.row_count != partition.row_count
                or current_source_partition.artifact_path != partition.artifact_path
            ):
                raise SalesOrderSilverMaterializationError(
                    f"Report {SALES_ORDER_REPORT_ID}, partição "
                    f"{partition.partition_key}: a origem Bronze mudou durante "
                    "a materialização; execute novamente."
                )

            materialization = session.get(
                SilverPartitionMaterialization,
                (SALES_ORDER_REPORT_ID, partition.partition_key),
            )
            if (
                materialization is not None
                and materialization.source_run_id == partition.source_run_id
                and materialization.source_row_count == partition.row_count
                and materialization.output_row_count == partition.row_count
                and materialization.transformation_version
                == SALES_ORDER_MATERIALIZATION_VERSION
            ):
                return materialization.output_row_count

            session.execute(
                delete(SalesOrderLine).where(
                    SalesOrderLine.order_date == partition.partition_date
                )
            )
            batch = []
            for row in rows:
                batch.append(row)
                row_count += 1
                if len(batch) == self.BATCH_SIZE:
                    session.execute(insert(SalesOrderLine), batch)
                    batch.clear()
            if batch:
                session.execute(insert(SalesOrderLine), batch)

            if row_count != partition.row_count:
                raise SalesOrderSilverMaterializationError(
                    f"Report {SALES_ORDER_REPORT_ID}, partição "
                    f"{partition.partition_key}: origem declara "
                    f"{partition.row_count} registros, mas foram lidos {row_count}."
                )

            if materialization is None:
                materialization = SilverPartitionMaterialization(
                    report_id=SALES_ORDER_REPORT_ID,
                    partition_key=partition.partition_key,
                    source_run_id=partition.source_run_id,
                    source_row_count=partition.row_count,
                    output_row_count=row_count,
                    transformation_version=SALES_ORDER_MATERIALIZATION_VERSION,
                    materialized_at=datetime.now(timezone.utc),
                )
                session.add(materialization)
            else:
                materialization.source_run_id = partition.source_run_id
                materialization.source_row_count = partition.row_count
                materialization.output_row_count = row_count
                materialization.transformation_version = (
                    SALES_ORDER_MATERIALIZATION_VERSION
                )
                materialization.materialized_at = datetime.now(timezone.utc)
        return row_count
