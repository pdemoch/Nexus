from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Protocol

from app.modules.bronze.application.datasets import ArtifactReader


LOT_BALANCE_REPORT_ID = 624
COST_POSITION_REPORT_ID = 625


@dataclass(frozen=True)
class InventorySourcePartition:
    report_id: int
    partition_key: str
    snapshot_date: date
    artifact_path: str
    row_count: int
    source_run_id: str
    source_started_at: datetime
    source_completed_at: datetime


@dataclass(frozen=True)
class InventorySilverMaterializationResult:
    report_id: int
    partition_key: str
    source_run_id: str
    row_count: int


class InventorySilverRepository(Protocol):
    def list_partitions(self) -> list[InventorySourcePartition]: ...

    def replace_lot_balance(
        self,
        partition: InventorySourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int: ...

    def replace_cost_position(
        self,
        partition: InventorySourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int: ...


class InventorySilverMaterializationError(RuntimeError):
    pass


class InventorySilverMaterializer:
    def __init__(
        self,
        repository: InventorySilverRepository,
        artifact_reader: ArtifactReader,
    ) -> None:
        self._repository = repository
        self._artifact_reader = artifact_reader

    def materialize(self) -> list[InventorySilverMaterializationResult]:
        results = []
        for partition in self._repository.list_partitions():
            if partition.row_count <= 0:
                raise InventorySilverMaterializationError(
                    f"Report {partition.report_id}, partição "
                    f"{partition.partition_key}: contagem de origem inválida."
                )
            source_rows = self._artifact_reader.iter_records(partition.artifact_path)
            if partition.report_id == LOT_BALANCE_REPORT_ID:
                row_count = self._repository.replace_lot_balance(
                    partition,
                    self._lot_balance_rows(partition, source_rows),
                )
            elif partition.report_id == COST_POSITION_REPORT_ID:
                row_count = self._repository.replace_cost_position(
                    partition,
                    self._cost_position_rows(partition, source_rows),
                )
            else:
                raise InventorySilverMaterializationError(
                    f"Report inesperado no piloto Silver: {partition.report_id}."
                )
            if row_count != partition.row_count:
                raise InventorySilverMaterializationError(
                    f"Report {partition.report_id}, partição "
                    f"{partition.partition_key}: materializados {row_count} de "
                    f"{partition.row_count} registros."
                )
            results.append(
                InventorySilverMaterializationResult(
                    report_id=partition.report_id,
                    partition_key=partition.partition_key,
                    source_run_id=partition.source_run_id,
                    row_count=row_count,
                )
            )
        return results

    @staticmethod
    def _lot_balance_rows(
        partition: InventorySourcePartition,
        records: Iterator[dict[str, Any]],
    ) -> Iterator[dict[str, Any]]:
        for row_number, record in enumerate(records, start=1):
            yield {
                **InventorySilverMaterializer._lineage(partition, row_number),
                "branch_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_filial"
                ),
                "product_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_produto"
                ),
                "location_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_local"
                ),
                "lot_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_lotectl"
                ),
                "lot_number": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_numlote"
                ),
                "counterparty_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_clifor"
                ),
                "counterparty_store": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_loja"
                ),
                "source_date": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b8_data"
                ),
                "balance": InventorySilverMaterializer._source_decimal(
                    partition, row_number, record, "b8_saldo"
                ),
            }

    @staticmethod
    def _cost_position_rows(
        partition: InventorySourcePartition,
        records: Iterator[dict[str, Any]],
    ) -> Iterator[dict[str, Any]]:
        for row_number, record in enumerate(records, start=1):
            yield {
                **InventorySilverMaterializer._lineage(partition, row_number),
                "branch_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b2_filial"
                ),
                "product_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b2_cod"
                ),
                "location_code": InventorySilverMaterializer._source_text(
                    partition, row_number, record, "b2_local"
                ),
                "unit_cost_brl": InventorySilverMaterializer._source_decimal(
                    partition, row_number, record, "b2_cm1"
                ),
            }

    @staticmethod
    def _lineage(
        partition: InventorySourcePartition,
        row_number: int,
    ) -> dict[str, Any]:
        return {
            "snapshot_date": partition.snapshot_date,
            "source_run_id": partition.source_run_id,
            "source_row_number": row_number,
            "source_started_at": partition.source_started_at,
            "source_completed_at": partition.source_completed_at,
        }

    @staticmethod
    def _source_text(
        partition: InventorySourcePartition,
        row_number: int,
        record: dict[str, Any],
        field: str,
    ) -> str | None:
        value = record.get(field)
        if value is not None and not isinstance(value, str):
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, linha {row_number}: "
                f"campo {field} deve ser texto ou nulo."
            )
        return value

    @staticmethod
    def _source_decimal(
        partition: InventorySourcePartition,
        row_number: int,
        record: dict[str, Any],
        field: str,
    ) -> Decimal:
        value = record.get(field)
        if isinstance(value, bool) or value is None:
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, linha {row_number}: "
                f"campo decimal {field} ausente ou inválido."
            )
        if isinstance(value, float):
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, linha {row_number}: "
                f"campo decimal {field} foi lido como ponto flutuante."
            )
        try:
            number = value if isinstance(value, Decimal) else Decimal(str(value))
        except (InvalidOperation, ValueError) as error:
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, linha {row_number}: "
                f"campo decimal {field} possui formato inválido."
            ) from error
        if not number.is_finite():
            raise InventorySilverMaterializationError(
                f"Report {partition.report_id}, linha {row_number}: "
                f"campo decimal {field} deve ser finito."
            )
        return number
