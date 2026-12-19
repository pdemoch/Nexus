import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import sessionmaker

from app.core.database import SessionLocal
from app.models import (
    DatasetPartition,
    ExtractionPartitionComparison,
    ExtractionPartitionTask,
    ExtractionRun,
)
from app.modules.bronze.application.run_queue import PartitionTaskCompletion

logger = logging.getLogger(__name__)


class SqlAlchemyExtractionRunRepository:
    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def recover_stale_tasks(
        self,
        cutoff: datetime,
        recovered_at: datetime,
        max_attempts: int,
    ) -> None:
        with self._session_factory.begin() as session:
            stale_tasks = session.scalars(
                select(ExtractionPartitionTask)
                .where(
                    ExtractionPartitionTask.status == "running",
                    ExtractionPartitionTask.heartbeat_at < cutoff,
                )
                .with_for_update(skip_locked=True)
            ).all()
            affected_run_ids = set()
            for task in stale_tasks:
                run = session.scalar(
                    select(ExtractionRun)
                    .where(ExtractionRun.run_id == task.run_id)
                    .with_for_update()
                )
                if run is None:
                    raise RuntimeError(f"Execução {task.run_id} não encontrada.")
                affected_run_ids.add(run.run_id)
                if task.attempt_count >= max_attempts:
                    task.status = "failed"
                    task.completed_at = recovered_at
                    task.error_message = (
                        "A tarefa excedeu o limite de tentativas após perder o worker."
                    )
                    run.error_message = run.error_message or task.error_message
                    self._cancel_queued_tasks(session, run.run_id, recovered_at)
                    logger.error(
                        "Partição stale encerrada como falha run=%s partition=%s",
                        run.run_id,
                        task.partition_key,
                    )
                else:
                    task.status = "queued"
                    task.started_at = None
                    task.heartbeat_at = None
                    task.worker_id = None
                    task.lease_id = None
                    logger.warning(
                        "Partição stale re-enfileirada run=%s partition=%s attempt=%s",
                        run.run_id,
                        task.partition_key,
                        task.attempt_count,
                    )
                run.heartbeat_at = recovered_at

            for run_id in affected_run_ids:
                run = session.get(ExtractionRun, run_id)
                if run is not None and run.error_message:
                    self._fail_run_if_idle(session, run, recovered_at)

    def claim_next_task(
        self,
        worker_id: str,
        now: datetime,
    ) -> dict[str, Any] | None:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ExtractionPartitionTask)
                .join(
                    ExtractionRun,
                    ExtractionRun.run_id == ExtractionPartitionTask.run_id,
                )
                .where(
                    ExtractionPartitionTask.status == "queued",
                    ExtractionRun.status.in_(("queued", "running")),
                    ExtractionRun.error_message.is_(None),
                )
                .order_by(
                    ExtractionPartitionTask.sequence_number,
                    ExtractionRun.created_at,
                    ExtractionPartitionTask.created_at,
                    ExtractionPartitionTask.task_id,
                )
                .with_for_update(
                    skip_locked=True,
                    of=ExtractionPartitionTask,
                )
                .limit(1)
            )
            if task is None:
                return None

            run = session.scalar(
                select(ExtractionRun)
                .where(ExtractionRun.run_id == task.run_id)
                .with_for_update()
            )
            if run is None:
                raise RuntimeError(f"Execução {task.run_id} não encontrada.")
            if run.status not in ("queued", "running") or run.error_message:
                task.status = "cancelled"
                task.completed_at = now
                return None

            if run.status == "queued":
                run.status = "running"
                run.started_at = now
            run.heartbeat_at = now
            task.status = "running"
            task.attempt_count += 1
            task.started_at = now
            task.heartbeat_at = now
            task.worker_id = worker_id
            task.lease_id = str(uuid.uuid4())
            return {
                "task_id": task.task_id,
                "lease_id": task.lease_id,
                "worker_id": worker_id,
                "run_id": run.run_id,
                "report_id": run.report_id,
                "partition_key": task.partition_key,
                "extraction_date": task.extraction_date,
                "snapshot_date": run.snapshot_date,
            }

    def heartbeat_task(
        self,
        task_id: str,
        lease_id: str,
        updated_at: datetime,
    ) -> None:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ExtractionPartitionTask)
                .where(
                    ExtractionPartitionTask.task_id == task_id,
                    ExtractionPartitionTask.lease_id == lease_id,
                    ExtractionPartitionTask.status == "running",
                )
                .with_for_update()
            )
            if task is None:
                raise RuntimeError(f"A tarefa {task_id} perdeu o lease do worker.")
            run = session.get(ExtractionRun, task.run_id)
            if run is None:
                raise RuntimeError(f"Execução {task.run_id} não encontrada.")
            task.heartbeat_at = updated_at
            run.heartbeat_at = updated_at

    def complete_partition_task(
        self,
        task_id: str,
        lease_id: str,
        partition: dict[str, Any],
        completed_at: datetime,
    ) -> PartitionTaskCompletion:
        previous_artifact_path = None
        completion = PartitionTaskCompletion(None, None, None)
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ExtractionPartitionTask)
                .where(
                    ExtractionPartitionTask.task_id == task_id,
                    ExtractionPartitionTask.lease_id == lease_id,
                    ExtractionPartitionTask.status == "running",
                )
                .with_for_update()
            )
            if task is None:
                raise RuntimeError(f"A tarefa {task_id} perdeu o lease do worker.")
            if partition["partition_key"] != task.partition_key:
                raise ValueError("A partição publicada não corresponde à tarefa.")
            run = session.scalar(
                select(ExtractionRun)
                .where(ExtractionRun.run_id == task.run_id)
                .with_for_update()
            )
            if run is None or run.status != "running":
                raise RuntimeError(f"Execução {task.run_id} não está ativa.")

            previous_artifact_path = self._publish_partition_metadata(
                session,
                run,
                partition,
                completed_at,
            )
            task.status = "completed"
            task.completed_at = completed_at
            task.heartbeat_at = completed_at
            task.row_count = partition["row_count"]
            task.source_bytes = partition["source_bytes"]
            task.artifact_bytes = partition["artifact_bytes"]
            task.artifact_path = partition["artifact_path"]
            task.content_sha256 = partition["content_sha256"]
            task.schema_json = partition["schema"]
            task.error_message = None

            run.progress_current += 1
            run.row_count += partition["row_count"]
            run.source_bytes += partition["source_bytes"]
            run.artifact_bytes += partition["artifact_bytes"]
            run.heartbeat_at = completed_at
            run.schema_json = self._merge_schema(
                run.schema_json,
                partition["schema"],
            )
            artifact_paths = list(run.artifact_paths or [])
            artifact_paths.append(partition["artifact_path"])
            run.artifact_paths = artifact_paths[-3:]

            if run.error_message:
                completion = self._fail_run_if_idle(session, run, completed_at)
            elif run.progress_current >= run.progress_total:
                run.status = "completed"
                run.completed_at = completed_at
                completion = PartitionTaskCompletion(
                    "completed",
                    self._run_duration_seconds(run, completed_at),
                    None,
                )

        if previous_artifact_path == partition["artifact_path"]:
            previous_artifact_path = None
        return PartitionTaskCompletion(
            run_status=completion.run_status,
            duration_seconds=completion.duration_seconds,
            replaced_artifact_path=previous_artifact_path,
        )

    def fail_partition_task(
        self,
        task_id: str,
        lease_id: str,
        message: str,
        failed_at: datetime,
    ) -> PartitionTaskCompletion:
        with self._session_factory.begin() as session:
            task = session.scalar(
                select(ExtractionPartitionTask)
                .where(
                    ExtractionPartitionTask.task_id == task_id,
                    ExtractionPartitionTask.lease_id == lease_id,
                    ExtractionPartitionTask.status == "running",
                )
                .with_for_update()
            )
            if task is None:
                return PartitionTaskCompletion(None, None, None)
            run = session.scalar(
                select(ExtractionRun)
                .where(ExtractionRun.run_id == task.run_id)
                .with_for_update()
            )
            if run is None:
                raise RuntimeError(f"Execução {task.run_id} não encontrada.")

            task.status = "failed"
            task.completed_at = failed_at
            task.heartbeat_at = failed_at
            task.error_message = message
            run.error_message = run.error_message or message
            run.heartbeat_at = failed_at
            self._cancel_queued_tasks(session, run.run_id, failed_at)
            return self._fail_run_if_idle(session, run, failed_at)

    def list_referenced_artifact_paths(self) -> set[str]:
        with self._session_factory() as session:
            return set(session.scalars(select(DatasetPartition.artifact_path)))

    def list_active_artifact_ids(self) -> set[str]:
        with self._session_factory() as session:
            active_run_ids = set(
                session.scalars(
                    select(ExtractionRun.run_id).where(
                        ExtractionRun.status.in_(("queued", "running"))
                    )
                )
            )
            active_lease_ids = set(
                session.scalars(
                    select(ExtractionPartitionTask.lease_id).where(
                        ExtractionPartitionTask.status == "running",
                        ExtractionPartitionTask.lease_id.is_not(None),
                    )
                )
            )
            return active_run_ids | active_lease_ids

    @staticmethod
    def _publish_partition_metadata(
        session,
        run: ExtractionRun,
        partition: dict[str, Any],
        updated_at: datetime,
    ) -> str | None:
        content_sha256 = partition.get("content_sha256")
        if not content_sha256:
            raise ValueError(
                "A partição publicada não possui fingerprint SHA-256."
            )
        stored_partition = session.get(
            DatasetPartition,
            (run.report_id, partition["partition_key"]),
        )
        previous_artifact_path = None
        previous_run_id = None
        previous_sha256 = None
        previous_row_count = None
        previous_source_bytes = None
        previous_artifact_bytes = None
        if stored_partition is None:
            change_status = "new"
            stored_partition = DatasetPartition(
                report_id=run.report_id,
                partition_key=partition["partition_key"],
                artifact_path=partition["artifact_path"],
                source_run_id=run.run_id,
                row_count=partition["row_count"],
                source_bytes=partition["source_bytes"],
                artifact_bytes=partition["artifact_bytes"],
                content_sha256=content_sha256,
                schema_json=partition["schema"],
                updated_at=updated_at,
            )
            session.add(stored_partition)
        else:
            previous_artifact_path = stored_partition.artifact_path
            previous_run_id = stored_partition.source_run_id
            previous_sha256 = stored_partition.content_sha256
            previous_row_count = stored_partition.row_count
            previous_source_bytes = stored_partition.source_bytes
            previous_artifact_bytes = stored_partition.artifact_bytes
            if previous_sha256 is None:
                change_status = "baseline_missing"
            elif previous_sha256 == content_sha256:
                change_status = "unchanged"
            else:
                change_status = "changed"
            stored_partition.artifact_path = partition["artifact_path"]
            stored_partition.source_run_id = run.run_id
            stored_partition.row_count = partition["row_count"]
            stored_partition.source_bytes = partition["source_bytes"]
            stored_partition.artifact_bytes = partition["artifact_bytes"]
            stored_partition.content_sha256 = content_sha256
            stored_partition.schema_json = partition["schema"]
            stored_partition.updated_at = updated_at

        session.add(
            ExtractionPartitionComparison(
                run_id=run.run_id,
                partition_key=partition["partition_key"],
                report_id=run.report_id,
                previous_source_run_id=previous_run_id,
                change_status=change_status,
                previous_row_count=previous_row_count,
                row_count=partition["row_count"],
                previous_source_bytes=previous_source_bytes,
                source_bytes=partition["source_bytes"],
                previous_artifact_bytes=previous_artifact_bytes,
                artifact_bytes=partition["artifact_bytes"],
                previous_sha256=previous_sha256,
                content_sha256=content_sha256,
                compared_at=updated_at,
            )
        )
        return previous_artifact_path

    @staticmethod
    def _merge_schema(
        existing: dict[str, list[str]] | None,
        incoming: dict[str, list[str]],
    ) -> dict[str, list[str]]:
        merged = {key: list(values) for key, values in (existing or {}).items()}
        for key, values in incoming.items():
            merged[key] = sorted(set(merged.get(key, [])) | set(values))
        return merged

    @staticmethod
    def _cancel_queued_tasks(session, run_id: str, cancelled_at: datetime) -> None:
        session.execute(
            update(ExtractionPartitionTask)
            .where(
                ExtractionPartitionTask.run_id == run_id,
                ExtractionPartitionTask.status == "queued",
            )
            .values(
                status="cancelled",
                completed_at=cancelled_at,
                error_message="Cancelada porque outra partição da execução falhou.",
            )
        )

    def _fail_run_if_idle(
        self,
        session,
        run: ExtractionRun,
        failed_at: datetime,
    ) -> PartitionTaskCompletion:
        session.flush()
        running_count = session.scalar(
            select(func.count())
            .select_from(ExtractionPartitionTask)
            .where(
                ExtractionPartitionTask.run_id == run.run_id,
                ExtractionPartitionTask.status == "running",
            )
        )
        if running_count:
            return PartitionTaskCompletion(None, None, None)
        run.status = "failed"
        run.completed_at = failed_at
        return PartitionTaskCompletion(
            "failed",
            self._run_duration_seconds(run, failed_at),
            None,
        )

    @staticmethod
    def _run_duration_seconds(
        run: ExtractionRun,
        completed_at: datetime,
    ) -> float | None:
        if run.started_at is None:
            return None
        started_at = run.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        if completed_at.tzinfo is None:
            completed_at = completed_at.replace(tzinfo=timezone.utc)
        return max(0.0, (completed_at - started_at).total_seconds())
