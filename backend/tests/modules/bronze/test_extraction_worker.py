from datetime import date

from app.modules.bronze.application.extraction_worker import ExtractionWorker
from app.modules.bronze.application.run_queue import PartitionTaskCompletion


class FakeRunRepository:
    def __init__(self):
        self.heartbeats = []
        self.completed = None
        self.failed = None
        self.claimed = None

    def recover_stale_tasks(self, cutoff, recovered_at, max_attempts):
        self.recovery = (cutoff, recovered_at, max_attempts)

    def claim_next_task(self, worker_id, now):
        self.claimed = (worker_id, now)

    def heartbeat_task(self, task_id, lease_id, updated_at):
        self.heartbeats.append((task_id, lease_id, updated_at))

    def complete_partition_task(self, task_id, lease_id, partition, completed_at):
        self.completed = (task_id, lease_id, partition)
        return PartitionTaskCompletion("completed", 2.0, "old-artifact.jsonl.gz")

    def fail_partition_task(self, task_id, lease_id, message, failed_at):
        self.failed = (task_id, lease_id, message)
        return PartitionTaskCompletion("failed", 1.0, None)


class SuccessfulExtractor:
    async def extract_partition(
        self,
        report_id,
        run_id,
        lease_id,
        partition_key,
        extraction_date,
        heartbeat_callback,
    ):
        heartbeat_callback()
        return {
            "partition_key": partition_key,
            "artifact_path": "report=150/date=2021-01-01.run=attempt-1.jsonl.gz",
            "row_count": 1,
            "source_bytes": 10,
            "artifact_bytes": 8,
            "content_sha256": "a" * 64,
            "schema": {"value": ["integer"]},
        }


class FailingExtractor:
    async def extract_partition(self, **_kwargs):
        raise RuntimeError("request failed with secret-token")


def _task():
    return {
        "task_id": "task-1",
        "lease_id": "attempt-1",
        "run_id": "run-1",
        "report_id": 150,
        "partition_key": "2021-01-01",
        "extraction_date": date(2021, 1, 1),
    }


def _worker(repository, extractor, removed_artifacts=None):
    return ExtractionWorker(
        repository=repository,
        extractor_factory=extractor,
        token="secret-token",
        stale_minutes=30,
        worker_id="worker-1",
        artifact_remover=(
            removed_artifacts.append if removed_artifacts is not None else lambda _: None
        ),
    )


def test_worker_claims_work_with_its_identity():
    repository = FakeRunRepository()
    worker = _worker(repository, SuccessfulExtractor)

    assert worker.claim_next_task() is None
    assert repository.claimed[0] == "worker-1"


def test_worker_persists_partition_and_removes_replaced_artifact():
    repository = FakeRunRepository()
    removed_artifacts = []
    worker = _worker(repository, SuccessfulExtractor, removed_artifacts)

    worker.execute(_task())

    assert repository.completed[0:2] == ("task-1", "attempt-1")
    assert repository.completed[2]["partition_key"] == "2021-01-01"
    assert len(repository.heartbeats) == 1
    assert removed_artifacts == ["old-artifact.jsonl.gz"]
    assert repository.failed is None


def test_worker_redacts_token_when_persisting_failure():
    repository = FakeRunRepository()
    worker = _worker(repository, FailingExtractor)

    worker.execute(_task())

    assert repository.failed[0:2] == ("task-1", "attempt-1")
    assert "secret-token" not in repository.failed[2]
    assert "[REDACTED]" in repository.failed[2]
