import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from typing import Any, Protocol

from opentelemetry.trace import Status, StatusCode

from app.core.telemetry import get_tracer, record_run_duration
from app.modules.bronze.application.run_queue import PartitionTaskCompletion

logger = logging.getLogger(__name__)


class ExtractionRunRepository(Protocol):
    def recover_stale_tasks(
        self,
        cutoff: datetime,
        recovered_at: datetime,
        max_attempts: int,
    ) -> None: ...

    def claim_next_task(
        self,
        worker_id: str,
        now: datetime,
    ) -> dict[str, Any] | None: ...

    def heartbeat_task(
        self,
        task_id: str,
        lease_id: str,
        updated_at: datetime,
    ) -> None: ...

    def complete_partition_task(
        self,
        task_id: str,
        lease_id: str,
        partition: dict[str, Any],
        completed_at: datetime,
    ) -> PartitionTaskCompletion: ...

    def fail_partition_task(
        self,
        task_id: str,
        lease_id: str,
        message: str,
        failed_at: datetime,
    ) -> PartitionTaskCompletion: ...


class Extractor(Protocol):
    async def extract_partition(
        self,
        report_id: int,
        run_id: str,
        lease_id: str,
        partition_key: str,
        extraction_date: date | None,
        heartbeat_callback: Callable[[], None],
    ) -> dict[str, Any]: ...


class ExtractionWorker:
    def __init__(
        self,
        repository: ExtractionRunRepository,
        extractor_factory: Callable[[], Extractor],
        token: str,
        stale_minutes: int,
        worker_id: str,
        artifact_remover: Callable[[str], None],
        max_attempts: int = 3,
    ) -> None:
        self._repository = repository
        self._extractor_factory = extractor_factory
        self._token = token
        self._stale_minutes = stale_minutes
        self._worker_id = worker_id
        self._artifact_remover = artifact_remover
        self._max_attempts = max_attempts

    def recover_stale_tasks(self) -> None:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=self._stale_minutes)
        self._repository.recover_stale_tasks(
            cutoff,
            now,
            self._max_attempts,
        )

    def claim_next_task(self) -> dict[str, Any] | None:
        return self._repository.claim_next_task(
            self._worker_id,
            datetime.now(timezone.utc),
        )

    def execute(self, task: dict[str, Any]) -> None:
        task_id = task["task_id"]
        lease_id = task["lease_id"]
        with get_tracer(__name__).start_as_current_span(
            "nexus2.bronze.partition"
        ) as span:
            span.set_attribute("nexus2.report_id", task["report_id"])
            span.set_attribute("nexus2.run_id", task["run_id"])
            span.set_attribute("nexus2.partition_key", task["partition_key"])
            span.set_attribute("nexus2.task_id", task_id)
            try:
                extractor = self._extractor_factory()
                partition = asyncio.run(
                    extractor.extract_partition(
                        report_id=task["report_id"],
                        run_id=task["run_id"],
                        lease_id=lease_id,
                        partition_key=task["partition_key"],
                        extraction_date=task["extraction_date"],
                        heartbeat_callback=lambda: self._repository.heartbeat_task(
                            task_id,
                            lease_id,
                            datetime.now(timezone.utc),
                        ),
                    )
                )
                completion = self._repository.complete_partition_task(
                    task_id,
                    lease_id,
                    partition,
                    datetime.now(timezone.utc),
                )
                if completion.replaced_artifact_path:
                    self._artifact_remover(completion.replaced_artifact_path)
                if completion.run_status and completion.duration_seconds is not None:
                    record_run_duration(
                        task["report_id"],
                        completion.run_status,
                        completion.duration_seconds,
                    )
                span.set_attribute("nexus2.row_count", partition["row_count"])
                span.set_attribute(
                    "nexus2.artifact_bytes",
                    partition["artifact_bytes"],
                )
                logger.info(
                    "Partição concluída report=%s run=%s partition=%s rows=%s",
                    task["report_id"],
                    task["run_id"],
                    task["partition_key"],
                    partition["row_count"],
                )
                if completion.run_status == "completed":
                    logger.info(
                        "Run concluída report=%s run=%s",
                        task["report_id"],
                        task["run_id"],
                    )
            except Exception as error:
                logger.exception(
                    "Falha na partição report=%s run=%s key=%s",
                    task["report_id"],
                    task["run_id"],
                    task["partition_key"],
                )
                message = str(error)
                if self._token:
                    message = message.replace(self._token, "[REDACTED]")
                completion = self._repository.fail_partition_task(
                    task_id,
                    lease_id,
                    message[:4000],
                    datetime.now(timezone.utc),
                )
                if completion.run_status and completion.duration_seconds is not None:
                    record_run_duration(
                        task["report_id"],
                        completion.run_status,
                        completion.duration_seconds,
                    )
                span.set_attribute("error.type", type(error).__name__)
                span.set_status(Status(StatusCode.ERROR))
