import asyncio
import gzip
import json
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

from app.core.settings import settings
from app.modules.bronze.application.extraction import ExtractionService
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_writer import (
    JsonlArtifactWriter,
)


class InMemoryReportSource:
    def __init__(self, rows):
        self.rows = rows
        self.requests = []

    @asynccontextmanager
    async def open(self):
        yield self

    async def iter_rows(self, report_id, extraction_date):
        self.requests.append((report_id, extraction_date))
        for row in self.rows:
            yield row


class FailingReportSource(InMemoryReportSource):
    async def iter_rows(self, report_id, extraction_date):
        self.requests.append((report_id, extraction_date))
        raise RuntimeError("source failed")
        yield


def _read_rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def test_extraction_service_publishes_one_partition_streaming_rows(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    extraction_date = date(2026, 12, 1)
    source = InMemoryReportSource([{"id": 1, "active": True}])
    service = ExtractionService(source, JsonlArtifactWriter)
    heartbeats = []

    partition = asyncio.run(
        service.extract_partition(
            report_id=150,
            run_id="parent-run",
            lease_id="attempt-1",
            partition_key=extraction_date.isoformat(),
            extraction_date=extraction_date,
            heartbeat_callback=lambda: heartbeats.append(True),
        )
    )

    artifact_path = tmp_path / partition["artifact_path"]
    assert partition["row_count"] == 1
    assert partition["schema"] == {"active": ["boolean"], "id": ["integer"]}
    assert partition["content_sha256"]
    assert _read_rows(artifact_path) == [{"id": 1, "active": True}]
    assert source.requests == [(150, extraction_date)]
    assert heartbeats == [True]


def test_concurrent_partitions_of_one_run_use_isolated_staging(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    source = InMemoryReportSource([{"id": 1}])
    service = ExtractionService(source, JsonlArtifactWriter)

    async def extract_both():
        return await asyncio.gather(
            service.extract_partition(
                150,
                "parent-run",
                "attempt-start",
                "2026-12-01",
                date(2026, 12, 1),
                lambda: None,
            ),
            service.extract_partition(
                150,
                "parent-run",
                "attempt-end",
                "2026-12-31",
                date(2026, 12, 31),
                lambda: None,
            ),
        )

    partitions = asyncio.run(extract_both())
    paths = [partition["artifact_path"] for partition in partitions]

    assert paths[0] != paths[1]
    assert all((tmp_path / path).exists() for path in paths)
    assert not list(tmp_path.glob("report=150/.staging-*"))


def test_snapshot_partition_uses_anchored_date_and_no_gobi_date_filter(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    target_date = date(2026, 12, 16)
    source = InMemoryReportSource([{"id": 1}])
    service = ExtractionService(source, JsonlArtifactWriter)

    partition = asyncio.run(
        service.extract_partition(
            report_id=624,
            run_id="parent-run",
            lease_id="attempt-snapshot",
            partition_key=target_date.isoformat(),
            extraction_date=None,
            heartbeat_callback=lambda: None,
        )
    )

    assert source.requests == [(624, None)]
    assert "snapshot_date=2026-12-16" in partition["artifact_path"]


def test_failed_partition_keeps_previous_artifact_and_discards_staging(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    extraction_date = date(2026, 12, 1)
    previous = JsonlArtifactWriter(150, "previous-run", "history")
    previous.begin_partition(extraction_date.isoformat())
    previous.write({"value": "previous"})
    previous_path = previous.commit_partition()[0]
    previous.finalize()

    service = ExtractionService(FailingReportSource([]), JsonlArtifactWriter)
    try:
        asyncio.run(
            service.extract_partition(
                report_id=150,
                run_id="failed-run",
                lease_id="failed-attempt",
                partition_key=extraction_date.isoformat(),
                extraction_date=extraction_date,
                heartbeat_callback=lambda: None,
            )
        )
    except RuntimeError as error:
        assert str(error) == "source failed"
    else:
        raise AssertionError("Expected the partition extraction to fail.")

    assert previous_path.exists()
    assert _read_rows(previous_path) == [{"value": "previous"}]
    assert not list(Path(tmp_path, "report=150").glob(".staging-*"))
