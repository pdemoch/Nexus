from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterator, Protocol

from app.modules.bronze.application.datasets import ArtifactReader
from app.modules.silver.products.application.product_code import normalize_product_code


SITE_SALES_REPORT_ID = 629


@dataclass(frozen=True)
class SiteSalesSourcePartition:
    partition_key: str
    partition_date: date
    artifact_path: str
    row_count: int
    source_run_id: str
    source_started_at: datetime
    source_completed_at: datetime


@dataclass(frozen=True)
class SiteSalesMaterializationResult:
    partition_key: str
    source_run_id: str
    row_count: int


class SiteSalesSilverRepository(Protocol):
    def list_partitions(self) -> list[SiteSalesSourcePartition]: ...

    def replace_partition(
        self,
        partition: SiteSalesSourcePartition,
        rows: Iterator[dict[str, Any]],
    ) -> int: ...


class SiteSalesSilverMaterializationError(RuntimeError):
    pass


class SiteSalesSilverMaterializer:
    def __init__(
        self,
        repository: SiteSalesSilverRepository,
        artifact_reader: ArtifactReader,
    ) -> None:
        self._repository = repository
        self._artifact_reader = artifact_reader

    def materialize(self) -> list[SiteSalesMaterializationResult]:
        results = []
        for partition in self._repository.list_partitions():
            if partition.row_count < 0:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{partition.partition_key}: contagem de origem inválida."
                )
            source_rows = self._artifact_reader.iter_records(partition.artifact_path)
            row_count = self._repository.replace_partition(
                partition,
                self._rows(partition, source_rows),
            )
            if row_count != partition.row_count:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, partição "
                    f"{partition.partition_key}: materializados {row_count} de "
                    f"{partition.row_count} registros."
                )
            results.append(
                SiteSalesMaterializationResult(
                    partition_key=partition.partition_key,
                    source_run_id=partition.source_run_id,
                    row_count=row_count,
                )
            )
        return results

    def _rows(
        self,
        partition: SiteSalesSourcePartition,
        records: Iterator[dict[str, Any]],
    ) -> Iterator[dict[str, Any]]:
        for row_number, record in enumerate(records, start=1):
            emission_date = self._source_date(row_number, record)
            if emission_date != partition.partition_date:
                raise SiteSalesSilverMaterializationError(
                    f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                    "data_emissao não corresponde à partição."
                )
            product_code = normalize_product_code(
                record.get("produto"),
                SITE_SALES_REPORT_ID,
                row_number,
            )
            quantity_units = self._source_decimal(row_number, record, "qtd")
            yield {
                "emission_date": emission_date,
                "source_run_id": partition.source_run_id,
                "source_row_number": row_number,
                "source_started_at": partition.source_started_at,
                "source_completed_at": partition.source_completed_at,
                "branch_code": self._source_text(
                    row_number, record, "filial"
                ),
                "location_code": self._source_text(
                    row_number, record, "c6_local"
                ),
                "order_code": self._source_text(
                    row_number, record, "pedido"
                ),
                "product_code": product_code,
                "customer_code": self._source_text(
                    row_number, record, "cliente"
                ),
                "salesperson_code": self._source_text(
                    row_number, record, "cod_vendedor"
                ),
                "quantity_units": quantity_units,
                "total_amount_brl": self._source_decimal(
                    row_number, record, "valor"
                ),
            }

    @staticmethod
    def _source_date(
        row_number: int,
        record: dict[str, Any],
    ) -> date:
        value = record.get("data_emissao")
        if not isinstance(value, str):
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                "data_emissao deve estar no formato AAAAMMDD."
            )
        try:
            parsed = datetime.strptime(value, "%Y%m%d").date()
        except ValueError as error:
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                "data_emissao possui formato inválido."
            ) from error
        if parsed.strftime("%Y%m%d") != value:
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                "data_emissao possui formato inválido."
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
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                f"campo {field} deve ser texto ou código numérico."
            )
        if isinstance(value, int):
            return str(value)
        if isinstance(value, Decimal) and value.is_finite():
            return format(value, "f")
        raise SiteSalesSilverMaterializationError(
            f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
            f"campo {field} deve ser texto ou código numérico."
        )

    @staticmethod
    def _source_decimal(
        row_number: int,
        record: dict[str, Any],
        field: str,
    ) -> Decimal:
        value = record.get(field)
        if isinstance(value, bool) or value is None or isinstance(value, float):
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} ausente ou inválido."
            )
        try:
            number = value if isinstance(value, Decimal) else Decimal(str(value))
        except (InvalidOperation, ValueError) as error:
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} possui formato inválido."
            ) from error
        if not number.is_finite():
            raise SiteSalesSilverMaterializationError(
                f"Report {SITE_SALES_REPORT_ID}, linha {row_number}: "
                f"campo decimal {field} deve ser finito."
            )
        return number
