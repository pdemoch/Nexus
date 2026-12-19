from datetime import date
from typing import Any, Iterator

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import sessionmaker

from app.modules.silver.inventory.application.materializer import (
    COST_POSITION_REPORT_ID,
    LOT_BALANCE_REPORT_ID,
    InventorySilverMaterializationError,
    InventorySourcePartition,
)
from app.core.database import SessionLocal
from app.models import (
    DatasetPartition,
    ExtractionRun,
    InventoryCostPositionSnapshot,
    InventoryLotBalanceSnapshot,
)


class SqlAlchemyInventorySilverRepository:
    BATCH_SIZE = 1000

    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def list_partitions(self) -> list[InventorySourcePartition]:
        with self._session_factory() as session:
            materialized_runs = {
                (LOT_BALANCE_REPORT_ID, snapshot_date): run_id
                for snapshot_date, run_id in session.execute(
                    select(
                        InventoryLotBalanceSnapshot.snapshot_date,
                        InventoryLotBalanceSnapshot.source_run_id,
                    ).distinct()
                )
            }
            materialized_runs.update(
                {
                    (COST_POSITION_REPORT_ID, snapshot_date): run_id
                    for snapshot_date, run_id in session.execute(
                        select(
                            InventoryCostPositionSnapshot.snapshot_date,
                            InventoryCostPositionSnapshot.source_run_id,
                        ).distinct()
                    )
                }
            )
            rows = session.execute(
                select(DatasetPartition, ExtractionRun)
                .outerjoin(
                    ExtractionRun,
                    DatasetPartition.source_run_id == ExtractionRun.run_id,
                )
                .where(
                    DatasetPartition.report_id.in_(
                        (LOT_BALANCE_REPORT_ID, COST_POSITION_REPORT_ID)
                    )
                )
                .order_by(
                    DatasetPartition.report_id,
                    DatasetPartition.partition_key,
                )
            ).all()

        partitions = []
        for stored_partition, run in rows:
            if stored_partition.source_run_id is None or run is None:
                raise InventorySilverMaterializationError(
                    f"Report {stored_partition.report_id}, partição "
                    f"{stored_partition.partition_key}: linhagem do run ausente."
                )
            if run.report_id != stored_partition.report_id:
                raise InventorySilverMaterializationError(
                    f"Report {stored_partition.report_id}, partição "
                    f"{stored_partition.partition_key}: run de origem incompatível."
                )
            if (
                run.status != "completed"
                or run.started_at is None
                or run.completed_at is None
            ):
                raise InventorySilverMaterializationError(
                    f"Report {stored_partition.report_id}, partição "
                    f"{stored_partition.partition_key}: o run de origem não foi "
                    "concluído com sucesso."
                )
            try:
                snapshot_date = date.fromisoformat(stored_partition.partition_key)
            except ValueError as error:
                raise InventorySilverMaterializationError(
                    f"Report {stored_partition.report_id}: chave de partição "
                    f"inválida ({stored_partition.partition_key})."
                ) from error
            partitions.append(
                InventorySourcePartition(
                    report_id=stored_partition.report_id,
                    partition_key=stored_partition.partition_key,
                    snapshot_date=snapshot_date,
                    artifact_path=stored_partition.artifact_path,
                    row_count=stored_partition.row_count,
                    source_run_id=run.run_id,
                    source_started_at=run.started_at,
                    source_completed_at=run.completed_at,
                )
            )
        return [
            partition
            for partition in partitions
            if materialized_runs.get(
                (partition.report_id, partition.snapshot_date)
            )
            != partition.source_run_id
        ]

    def replace_lot_balance(
        self,
        partition: InventorySourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int:
        if partition.report_id != LOT_BALANCE_REPORT_ID:
            raise InventorySilverMaterializationError(
                "A partição não pertence ao report de saldo por lote 624."
            )
        return self._replace_partition(
            InventoryLotBalanceSnapshot,
            partition,
            rows,
        )

    def replace_cost_position(
        self,
        partition: InventorySourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int:
        if partition.report_id != COST_POSITION_REPORT_ID:
            raise InventorySilverMaterializationError(
                "A partição não pertence ao report de custo por posição 625."
            )
        return self._replace_partition(
            InventoryCostPositionSnapshot,
            partition,
            rows,
        )

    def _replace_partition(
        self,
        model: (
            type[InventoryLotBalanceSnapshot]
            | type[InventoryCostPositionSnapshot]
        ),
        partition: InventorySourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int:
        if partition.row_count <= 0:
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, partição "
                f"{partition.partition_key}: contagem de origem inválida."
            )

        row_count = 0
        with self._session_factory.begin() as session:
            session.execute(
                delete(model).where(model.snapshot_date == partition.snapshot_date)
            )
            batch = []
            for row in rows:
                batch.append(row)
                row_count += 1
                if len(batch) == self.BATCH_SIZE:
                    session.execute(insert(model), batch)
                    batch.clear()
            if batch:
                session.execute(insert(model), batch)

            if row_count != partition.row_count:
                raise InventorySilverMaterializationError(
                    f"Report {partition.report_id}, partição "
                    f"{partition.partition_key}: origem declara "
                    f"{partition.row_count} registros, mas foram lidos {row_count}."
                )
        return row_count
