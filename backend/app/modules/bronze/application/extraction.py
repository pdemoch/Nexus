import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from app.core.telemetry import record_partition
from app.modules.bronze.application.catalog import DATASET_BY_ID
from app.modules.bronze.application.schema_profiler import SchemaProfiler


class ReportReader(Protocol):
    def iter_rows(
        self,
        report_id: int,
        extraction_date: date | None,
    ) -> AsyncIterator[Any]: ...


class ReportSource(Protocol):
    def open(self) -> AbstractAsyncContextManager[ReportReader]: ...


class ArtifactPublisher(Protocol):
    published_count: int
    content_sha256: str

    def begin_partition(self, partition_key: str) -> None: ...

    def write(self, row: dict[str, Any]) -> int: ...

    def commit_partition(self) -> tuple[Path, int]: ...

    def artifact_reference(self, path: Path) -> str: ...

    def remove_artifact(self, reference: str) -> None: ...

    def finalize(self) -> list[Path]: ...

    def discard_staging(self) -> None: ...


class ExtractionService:
    def __init__(
        self,
        source: ReportSource,
        publisher_factory: Callable[
            [int, str, str, str, str],
            ArtifactPublisher,
        ],
    ) -> None:
        self._source = source
        self._publisher_factory = publisher_factory

    async def extract_partition(
        self,
        report_id: int,
        run_id: str,
        lease_id: str,
        partition_key: str,
        extraction_date: date | None,
        heartbeat_callback: Callable[[], None],
    ) -> dict[str, Any]:
        dataset = DATASET_BY_ID[report_id]
        publisher = self._publisher_factory(
            report_id,
            run_id,
            dataset.retention_policy,
            lease_id,
            lease_id,
        )
        partition_profiler = SchemaProfiler()
        partition_row_count = 0
        partition_source_bytes = 0
        partition_artifact_bytes = 0
        last_heartbeat = time.monotonic()
        partition_started_at = time.perf_counter()
        try:
            publisher.begin_partition(partition_key)
            async with self._source.open() as report_reader:
                async for row in report_reader.iter_rows(
                    report_id,
                    extraction_date,
                ):
                    if not isinstance(row, dict):
                        raise TypeError(
                            f"Report {report_id} retornou um item que não é objeto JSON."
                        )
                    encoded_size = publisher.write(row)
                    partition_row_count += 1
                    partition_source_bytes += encoded_size
                    partition_profiler.observe(row)
                    if time.monotonic() - last_heartbeat >= 30:
                        heartbeat_callback()
                        last_heartbeat = time.monotonic()

            if dataset.extraction_mode == "snapshot" and partition_row_count == 0:
                raise RuntimeError(
                    f"O snapshot do report {report_id} veio vazio; "
                    "a versão atual foi preservada."
                )
            if (
                dataset.extraction_mode == "date"
                and partition_row_count == 0
                and not dataset.empty_response_is_valid
            ):
                raise RuntimeError(
                    f"O report {report_id} retornou uma partição vazia; "
                    "a versão anterior foi preservada."
                )

            heartbeat_callback()
            artifact_path, partition_artifact_bytes = publisher.commit_partition()
            artifact_reference = publisher.artifact_reference(artifact_path)
            publisher.finalize()
            schema = partition_profiler.snapshot()
            record_partition(
                report_id,
                "completed",
                partition_started_at,
                partition_row_count,
                partition_source_bytes,
                partition_artifact_bytes,
            )
            return {
                "partition_key": partition_key,
                "artifact_path": artifact_reference,
                "row_count": partition_row_count,
                "source_bytes": partition_source_bytes,
                "artifact_bytes": partition_artifact_bytes,
                "content_sha256": publisher.content_sha256,
                "schema": schema,
            }
        except Exception:
            record_partition(report_id, "failed", partition_started_at)
            publisher.discard_staging()
            raise

