from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import logging
from typing import Any, Iterator, Protocol

from app.modules.bronze.application.datasets import ArtifactReader


PRODUCT_CATALOG_REPORT_ID = 152
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProductCatalogSource:
    artifact_path: str
    row_count: int
    source_run_id: str
    source_started_at: datetime
    source_completed_at: datetime


@dataclass(frozen=True)
class ProductCatalogMaterializationResult:
    source_run_id: str
    row_count: int
    source_row_count: int
    duplicate_row_count: int
    conflicting_product_count: int


@dataclass(frozen=True)
class ProductCatalogLoadRecord:
    source_row_count: int
    product_count: int
    duplicate_row_count: int
    conflicting_product_count: int


@dataclass
class ProductCatalogRowStats:
    source_row_count: int = 0
    product_count: int = 0
    duplicate_row_count: int = 0
    conflicting_product_codes: set[str] = field(default_factory=set)

    @property
    def conflicting_product_count(self) -> int:
        return len(self.conflicting_product_codes)


@dataclass(frozen=True)
class ProductCatalogStatus:
    bronze_run_id: str | None
    bronze_status: str | None
    bronze_row_count: int
    silver_run_id: str | None
    silver_product_count: int
    silver_duplicate_row_count: int
    silver_conflicting_product_count: int
    silver_is_current: bool


class ProductCatalogRepository(Protocol):
    def get_current_source(self) -> ProductCatalogSource: ...

    def get_status(self) -> ProductCatalogStatus: ...

    def get_snapshot_row_count(self, source_run_id: str) -> int: ...

    def get_snapshot_load(self, source_run_id: str) -> ProductCatalogLoadRecord | None: ...

    def insert_snapshot(
        self,
        source: ProductCatalogSource,
        rows: Iterator[dict[str, Any]],
        stats: ProductCatalogRowStats,
        materialized_at: datetime,
    ) -> int: ...


class ProductCatalogMaterializationError(RuntimeError):
    pass


class ProductCatalogSilverMaterializer:
    def __init__(
        self,
        repository: ProductCatalogRepository,
        artifact_reader: ArtifactReader,
    ) -> None:
        self._repository = repository
        self._artifact_reader = artifact_reader

    def materialize(self) -> ProductCatalogMaterializationResult:
        source = self._repository.get_current_source()
        if source.row_count <= 0:
            raise ProductCatalogMaterializationError(
                "O snapshot atual do cadastro 152 está vazio."
            )
        existing_row_count = self._repository.get_snapshot_row_count(
            source.source_run_id
        )
        existing_load = self._repository.get_snapshot_load(source.source_run_id)
        if existing_load is not None:
            if (
                existing_row_count != existing_load.product_count
                or existing_load.source_row_count != source.row_count
            ):
                raise ProductCatalogMaterializationError(
                    "O snapshot Silver já existe com contagem diferente da "
                    "origem; extraia o report 152 novamente."
                )
            return ProductCatalogMaterializationResult(
                source_run_id=source.source_run_id,
                row_count=existing_load.product_count,
                source_row_count=existing_load.source_row_count,
                duplicate_row_count=existing_load.duplicate_row_count,
                conflicting_product_count=existing_load.conflicting_product_count,
            )
        if existing_row_count:
            raise ProductCatalogMaterializationError(
                "O catálogo Silver contém linhas sem manifesto de carga; "
                "reconcilie o snapshot antes de continuar."
            )
        stats = ProductCatalogRowStats()
        row_count = self._repository.insert_snapshot(
            source,
            self._rows(
                source,
                self._artifact_reader.iter_records(source.artifact_path),
                stats,
            ),
            stats,
            datetime.now(timezone.utc),
        )
        if row_count != stats.product_count:
            raise ProductCatalogMaterializationError(
                f"Report {PRODUCT_CATALOG_REPORT_ID}: materializados {row_count} "
                f"de {stats.product_count} produtos únicos."
            )
        if stats.duplicate_row_count:
            logger.warning(
                "Cadastro 152 materializado com duplicatas: run_id=%s "
                "source_rows=%s products=%s duplicate_rows=%s "
                "conflicting_products=%s; mantida a primeira ocorrência",
                source.source_run_id,
                stats.source_row_count,
                stats.product_count,
                stats.duplicate_row_count,
                stats.conflicting_product_count,
            )
        return ProductCatalogMaterializationResult(
            source_run_id=source.source_run_id,
            row_count=row_count,
            source_row_count=stats.source_row_count,
            duplicate_row_count=stats.duplicate_row_count,
            conflicting_product_count=stats.conflicting_product_count,
        )

    @staticmethod
    def _rows(
        source: ProductCatalogSource,
        records: Iterator[dict[str, Any]],
        stats: ProductCatalogRowStats,
    ) -> Iterator[dict[str, Any]]:
        first_occurrence_fingerprints: dict[str, str] = {}
        for row_number, record in enumerate(records, start=1):
            stats.source_row_count += 1
            product_code = _source_code(record.get("Codigo"), row_number)
            fingerprint = hashlib.sha256(
                json.dumps(
                    record,
                    sort_keys=True,
                    ensure_ascii=False,
                    default=str,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            first_fingerprint = first_occurrence_fingerprints.get(product_code)
            if first_fingerprint is not None:
                stats.duplicate_row_count += 1
                if fingerprint != first_fingerprint:
                    stats.conflicting_product_codes.add(product_code)
                continue
            first_occurrence_fingerprints[product_code] = fingerprint
            stats.product_count += 1
            description = _source_text(
                record.get("Descricao"),
                row_number,
                "Descricao",
            )
            yield {
                "product_code": product_code,
                "source_run_id": source.source_run_id,
                "source_row_number": row_number,
                "source_started_at": source.source_started_at,
                "source_completed_at": source.source_completed_at,
                "description": description,
                "group_code": _source_text(
                    record.get("Cod. Grupo"),
                    row_number,
                    "Cod. Grupo",
                ),
                "category": _source_text(
                    record.get("Categoria"),
                    row_number,
                    "Categoria",
                ),
            }
        if stats.source_row_count != source.row_count:
            raise ProductCatalogMaterializationError(
                f"Report {PRODUCT_CATALOG_REPORT_ID}: a origem declara "
                f"{source.row_count} registros, mas foram lidos "
                f"{stats.source_row_count}."
            )


def _source_code(value: object, row_number: int) -> str:
    if value is None or isinstance(value, bool) or isinstance(value, float):
        raise ProductCatalogMaterializationError(
            f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
            "o código do produto está ausente ou inválido."
        )
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ProductCatalogMaterializationError(
                f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
                "o código do produto está ausente ou inválido."
            )
        code = (
            format(value.to_integral_value(), "f")
            if value == value.to_integral_value()
            else format(value, "f")
        )
    elif isinstance(value, (str, int)):
        code = str(value).strip()
    else:
        raise ProductCatalogMaterializationError(
            f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
            "o código do produto está ausente ou inválido."
        )
    if not code:
        raise ProductCatalogMaterializationError(
            f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
            "o código do produto está vazio."
        )
    return code


def _source_text(value: object, row_number: int, field: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or isinstance(value, float):
        raise ProductCatalogMaterializationError(
            f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
            f"o campo {field} está inválido."
        )
    if isinstance(value, (str, int, Decimal)):
        return str(value).strip() or None
    raise ProductCatalogMaterializationError(
        f"Report {PRODUCT_CATALOG_REPORT_ID}, linha {row_number}: "
        f"o campo {field} está inválido."
    )
