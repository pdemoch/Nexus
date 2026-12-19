from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Iterator, Protocol

from app.modules.bronze.application.run_queue import RunSummary


@dataclass(frozen=True)
class DatasetInfo:
    report_id: int
    name: str
    extraction_mode: str
    retention_policy: str
    description: str


@dataclass(frozen=True)
class PartitionInfo:
    report_id: int
    partition_key: str
    artifact_path: str
    row_count: int
    source_bytes: int
    artifact_bytes: int
    schema_json: dict[str, list[str]] | None


@dataclass(frozen=True)
class DatasetOverview:
    report_id: int
    name: str
    extraction_mode: str
    retention_policy: str
    description: str
    stored_rows: int
    stored_bytes: int
    latest_run: RunSummary | None


@dataclass(frozen=True)
class PartitionCatalog:
    report_id: int
    report_name: str
    extraction_mode: str
    retention_policy: str
    partition_count: int
    total_rows: int
    oldest_date: str | None
    newest_date: str | None
    columns: list[str]
    partitions: list[PartitionInfo]


@dataclass(frozen=True)
class PreviewRecord:
    extraction_date: str
    data: dict[str, Any]


@dataclass(frozen=True)
class PreviewPage:
    report_id: int
    report_name: str
    start_date: str | None
    end_date: str | None
    total_rows: int
    offset: int
    limit: int
    columns: list[str]
    rows: list[PreviewRecord]


@dataclass(frozen=True)
class ExportArtifact:
    path: Path
    filename: str


class DatasetRepository(Protocol):
    def list_overviews(self) -> list[DatasetOverview]: ...

    def get_dataset(self, report_id: int) -> DatasetInfo | None: ...

    def get_partitions(
        self,
        report_id: int,
        start_key: str | None,
        end_key: str | None,
    ) -> list[PartitionInfo]: ...


class ArtifactReader(Protocol):
    def iter_records(self, artifact_path: str) -> Iterator[dict[str, Any]]: ...


class ExcelExporter(Protocol):
    def export(
        self,
        report_id: int,
        partitions: list[PartitionInfo],
        columns: list[str],
    ) -> Path: ...


class DatasetNotFound(Exception):
    pass


class InvalidPartitionSelection(Exception):
    pass


class EmptyDatasetExport(Exception):
    pass


class TooManyExportColumns(Exception):
    pass


class ArtifactUnavailable(Exception):
    pass


class ArtifactSchemaMismatch(Exception):
    pass


class ExcelCellTooLong(Exception):
    pass


class DatasetQueryService:
    def __init__(
        self,
        repository: DatasetRepository,
        artifact_reader: ArtifactReader,
        excel_exporter: ExcelExporter,
    ) -> None:
        self._repository = repository
        self._artifact_reader = artifact_reader
        self._excel_exporter = excel_exporter

    def list_datasets(self) -> list[DatasetOverview]:
        return self._repository.list_overviews()

    def list_partitions(self, report_id: int) -> PartitionCatalog:
        dataset = self._get_dataset(report_id)
        partitions = self._select_partitions(
            dataset=dataset,
            start_date=None,
            end_date=None,
            require_period=False,
        )
        dated_keys = [
            partition.partition_key
            for partition in partitions
            if partition.partition_key != "current"
        ]
        return PartitionCatalog(
            report_id=report_id,
            report_name=dataset.name,
            extraction_mode=dataset.extraction_mode,
            retention_policy=dataset.retention_policy,
            partition_count=len(partitions),
            total_rows=sum(partition.row_count for partition in partitions),
            oldest_date=min(dated_keys) if dated_keys else None,
            newest_date=max(dated_keys) if dated_keys else None,
            columns=self._partition_columns(partitions),
            partitions=partitions,
        )

    def preview(
        self,
        report_id: int,
        start_date: date | None,
        end_date: date | None,
        offset: int,
        limit: int,
    ) -> PreviewPage:
        dataset = self._get_dataset(report_id)
        partitions = self._select_partitions(dataset, start_date, end_date)
        rows: list[PreviewRecord] = []
        skipped = 0

        for partition in partitions:
            if len(rows) >= limit:
                break
            for record in self._artifact_reader.iter_records(partition.artifact_path):
                if skipped < offset:
                    skipped += 1
                    continue
                rows.append(
                    PreviewRecord(
                        extraction_date=partition.partition_key,
                        data=record,
                    )
                )
                if len(rows) >= limit:
                    break

        return PreviewPage(
            report_id=report_id,
            report_name=dataset.name,
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            total_rows=sum(partition.row_count for partition in partitions),
            offset=offset,
            limit=limit,
            columns=self._partition_columns(partitions),
            rows=rows,
        )

    def export(
        self,
        report_id: int,
        start_date: date | None,
        end_date: date | None,
    ) -> ExportArtifact:
        dataset = self._get_dataset(report_id)
        partitions = self._select_partitions(dataset, start_date, end_date)
        if sum(partition.row_count for partition in partitions) == 0:
            raise EmptyDatasetExport(
                "Não há linhas armazenadas para o período selecionado."
            )

        columns = self._partition_columns(partitions)
        if len(columns) + 1 > 16_384:
            raise TooManyExportColumns(
                "O conjunto excede o limite de colunas do Excel."
            )

        path = self._excel_exporter.export(report_id, partitions, columns)
        filename = f"nexus2-report-{report_id}"
        if start_date and end_date:
            filename += f"-{start_date.isoformat()}-to-{end_date.isoformat()}"
        return ExportArtifact(path=path, filename=f"{filename}.xlsx")

    def _get_dataset(self, report_id: int) -> DatasetInfo:
        dataset = self._repository.get_dataset(report_id)
        if dataset is None:
            raise DatasetNotFound("Relatório não encontrado.")
        return dataset

    def _select_partitions(
        self,
        dataset: DatasetInfo,
        start_date: date | None,
        end_date: date | None,
        require_period: bool = True,
    ) -> list[PartitionInfo]:
        is_dated = dataset.retention_policy != "current"
        if require_period and is_dated and (
            start_date is None or end_date is None
        ):
            raise InvalidPartitionSelection(
                "Informe o período da extração para este relatório."
            )
        if not is_dated and (start_date is not None or end_date is not None):
            raise InvalidPartitionSelection(
                "Este snapshot contém somente a versão atual e não usa período."
            )
        if start_date and end_date and start_date > end_date:
            raise InvalidPartitionSelection(
                "A data inicial deve ser anterior ou igual à data final."
            )

        return self._repository.get_partitions(
            report_id=dataset.report_id,
            start_key=(
                start_date.isoformat()
                if start_date and is_dated
                else None
            ),
            end_key=(
                end_date.isoformat()
                if end_date and is_dated
                else None
            ),
        )

    @staticmethod
    def _partition_columns(partitions: list[PartitionInfo]) -> list[str]:
        return sorted(
            {
                column
                for partition in partitions
                for column in (partition.schema_json or {})
            }
        )
