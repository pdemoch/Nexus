from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Protocol

from app.modules.bronze.application.datasets import ArtifactReader
from app.modules.silver.products.application.product_code import normalize_product_code

SALES_ORDER_REPORT_ID = 150
SALES_ORDER_MATERIALIZATION_VERSION = "1"


@dataclass(frozen=True)
class SalesOrderSourcePartition:
    partition_key: str
    partition_date: date
    artifact_path: str
    row_count: int
    source_run_id: str
    source_started_at: datetime
    source_completed_at: datetime


@dataclass(frozen=True)
class SalesOrderMaterializationResult:
    partition_key: str
    source_run_id: str
    row_count: int


class SalesOrderSilverRepository(Protocol):
    def list_partitions(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[SalesOrderSourcePartition]: ...

    def replace_partition(
        self,
        partition: SalesOrderSourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int: ...


class SalesOrderSilverMaterializationError(RuntimeError):
    pass


class SalesOrderSilverMaterializer:
    def __init__(
        self,
        repository: SalesOrderSilverRepository,
        artifact_reader: ArtifactReader,
    ) -> None:
        self._repository = repository
        self._artifact_reader = artifact_reader

    def materialize(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[SalesOrderMaterializationResult]:
        if start_date is not None and end_date is not None and start_date > end_date:
            raise SalesOrderSilverMaterializationError(
                "A data inicial não pode ser posterior à data final."
            )

        results = []
        for partition in self._repository.list_partitions(
            start_date,
            end_date,
        ):
            if partition.row_count < 0:
                raise SalesOrderSilverMaterializationError(
                    f"Report {SALES_ORDER_REPORT_ID}, partição "
                    f"{partition.partition_key}: contagem de origem inválida."
                )
            source_rows = self._artifact_reader.iter_records(partition.artifact_path)
            row_count = self._repository.replace_partition(
                partition,
                self._rows(partition, source_rows),
            )
            if row_count != partition.row_count:
                raise SalesOrderSilverMaterializationError(
                    f"Report {SALES_ORDER_REPORT_ID}, partição "
                    f"{partition.partition_key}: materializados {row_count} de "
                    f"{partition.row_count} registros."
                )
            results.append(
                SalesOrderMaterializationResult(
                    partition_key=partition.partition_key,
                    source_run_id=partition.source_run_id,
                    row_count=row_count,
                )
            )
        return results

    def _rows(
        self,
        partition: SalesOrderSourcePartition,
        records: Iterator[dict[str, Any]],
    ) -> Iterator[dict[str, Any]]:
        for row_number, record in enumerate(records, start=1):
            order_date = self._source_date(row_number, record)
            if order_date != partition.partition_date:
                raise SalesOrderSilverMaterializationError(
                    f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                    "dtapedido não corresponde à partição."
                )

            customer_code = self._source_text(row_number, record, "cliente")
            store_code = self._source_text(row_number, record, "loja")
            customer_store_key = self._customer_store_key(
                customer_code,
                store_code,
            )
            product_code = normalize_product_code(
                record.get("produto"),
                SALES_ORDER_REPORT_ID,
                row_number,
            )
            quantity_ordered = self._source_decimal(
                row_number, record, "qtpedido"
            )

            yield {
                "order_date": order_date,
                "source_run_id": partition.source_run_id,
                "source_row_number": row_number,
                "source_started_at": partition.source_started_at,
                "source_completed_at": partition.source_completed_at,
                "order_code": self._source_text(row_number, record, "pedido"),
                "customer_order_reference": self._source_text(
                    row_number, record, "pedido_cliente"
                ),
                "customer_code": customer_code,
                "store_code": store_code,
                "customer_store_key": customer_store_key,
                "product_code": product_code,
                "branch_code": self._source_text(row_number, record, "filial"),
                "invoice_branch_code": self._source_text(
                    row_number, record, "filialestfatu"
                ),
                "location_code": self._source_text(row_number, record, "local"),
                "delivery_date_raw": self._source_text(
                    row_number, record, "dtaentrega"
                ),
                "operation_code": self._source_text(row_number, record, "operacao"),
                "status": self._source_text(row_number, record, "status"),
                "channel_code": self._source_text(row_number, record, "canal"),
                "cfop": self._source_text(row_number, record, "cfop"),
                "source_origin": self._source_text(row_number, record, "origem"),
                "modality": self._source_text(row_number, record, "modalidade"),
                "cut_reason_code": self._source_text(
                    row_number, record, "cod_motivo_corte"
                ),
                "cut_reason_description": self._source_text(
                    row_number, record, "desc_motivo_corte"
                ),
                "salesperson_code": self._source_text(
                    row_number, record, "vendedor"
                ),
                "quantity_ordered": quantity_ordered,
                "quantity_pending": self._source_decimal(
                    row_number, record, "qtpendencia"
                ),
                "quantity_cut": self._source_decimal(
                    row_number, record, "qtcorte"
                ),
                "quantity_invoiced": self._source_decimal(
                    row_number, record, "qtfatura"
                ),
                "quantity_stock": self._source_decimal(
                    row_number, record, "qtestoque"
                ),
                "quantity_cd": self._source_decimal(
                    row_number, record, "qtcd"
                ),
                "amount_ordered": self._source_decimal(
                    row_number, record, "vlpedido"
                ),
                "amount_pending": self._source_decimal(
                    row_number, record, "vlpendencia"
                ),
                "amount_cut": self._source_decimal(
                    row_number, record, "vlcorte"
                ),
                "amount_invoiced": self._source_decimal(
                    row_number, record, "vlfatura"
                ),
                "amount_cd": self._source_decimal(row_number, record, "vlcd"),
            }

    @staticmethod
    def _customer_store_key(
        customer_code: str | None,
        store_code: str | None,
    ) -> str | None:
        if (
            customer_code is None
            or store_code is None
            or not customer_code.strip()
            or not store_code.strip()
        ):
            return None
        return f"{customer_code.strip()}_{store_code.strip()}"

    @staticmethod
    def _source_date(row_number: int, record: dict[str, Any]) -> date:
        value = record.get("dtapedido")
        if not isinstance(value, str):
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                "dtapedido deve estar no formato AAAAMMDD."
            )
        try:
            parsed = datetime.strptime(value, "%Y%m%d").date()
        except ValueError as error:
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                "dtapedido possui formato inválido."
            ) from error
        if parsed.strftime("%Y%m%d") != value:
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                "dtapedido possui formato inválido."
            )
        return parsed

    @staticmethod
    def _source_text(
        row_number: int,
        record: dict[str, Any],
        field: str,
    ) -> str | None:
        value = record.get(field)
        if value is None:
            return None
        if isinstance(value, str):
            return value
        if isinstance(value, bool):
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                f"campo {field} deve ser texto ou código numérico."
            )
        if isinstance(value, int):
            return str(value)
        if isinstance(value, Decimal) and value.is_finite():
            return format(value, "f")
        raise SalesOrderSilverMaterializationError(
            f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
            f"campo {field} deve ser texto ou código numérico."
        )

    @staticmethod
    def _source_decimal(
        row_number: int,
        record: dict[str, Any],
        field: str,
    ) -> Decimal | None:
        if field not in record:
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} ausente."
            )
        value = record[field]
        if value is None:
            return None
        if isinstance(value, bool) or isinstance(value, float):
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} inválido."
            )
        try:
            number = value if isinstance(value, Decimal) else Decimal(str(value))
        except (InvalidOperation, ValueError) as error:
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} possui formato inválido."
            ) from error
        if not number.is_finite():
            raise SalesOrderSilverMaterializationError(
                f"Report {SALES_ORDER_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} deve ser finito."
            )
        return number
