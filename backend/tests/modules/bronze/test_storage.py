import gzip
import json
from datetime import date

from app.core.settings import settings
from app.modules.bronze.infrastructure.storage.jsonl_fingerprint import fingerprint_rows
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_writer import (
    JsonlArtifactWriter,
)
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)


def _read_rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def test_date_partition_rerun_preserves_previous_artifact(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    run_date = date(2021, 1, 2)

    first = JsonlArtifactWriter(150, "run-1", "history")
    first.begin_partition(run_date.isoformat())
    first.write({"value": "original"})
    original_path = first.commit_partition()[0]
    first.finalize()

    second = JsonlArtifactWriter(150, "run-2", "history")
    second.begin_partition(run_date.isoformat())
    second.write({"value": "replacement"})
    published = second.commit_partition()[0]
    second.finalize()

    assert original_path != published
    assert _read_rows(original_path) == [{"value": "original"}]
    assert _read_rows(published) == [{"value": "replacement"}]
    assert len(list((tmp_path / "report=150").glob("date=*.jsonl.gz"))) == 2


def test_daily_snapshot_retains_prior_dates_and_current_snapshot_replaces(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path)

    for run_id, run_date in (
        ("run-1", date(2026, 12, 3)),
        ("run-2", date(2026, 12, 4)),
    ):
        writer = JsonlArtifactWriter(624, run_id, "daily_history")
        writer.begin_partition(run_date.isoformat())
        writer.write({"date": run_date.isoformat()})
        writer.commit_partition()
        writer.finalize()

    daily_files = sorted((tmp_path / "report=624").glob("snapshot_date=*.jsonl.gz"))
    assert len(daily_files) == 2

    current_versions = {}
    for run_id, value in (("run-3", "old"), ("run-4", "new")):
        writer = JsonlArtifactWriter(152, run_id, "current")
        writer.begin_partition(date(2026, 12, 4).isoformat())
        writer.write({"value": value})
        current_file = writer.commit_partition()[0]
        writer.finalize()
        current_versions[value] = current_file

    assert _read_rows(current_file) == [{"value": "new"}]
    assert _read_rows(current_versions["old"]) == [{"value": "old"}]
    assert len(list((tmp_path / "report=152").glob("*.jsonl.gz"))) == 2


def test_partition_fingerprint_is_stable_to_key_order_and_detects_changes(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    fingerprints = []
    artifact_paths = []
    for run_id, row in (
        ("run-1", {"a": 1, "b": "value"}),
        ("run-2", {"b": "value", "a": 1}),
        ("run-3", {"a": 2, "b": "value"}),
    ):
        writer = JsonlArtifactWriter(150, run_id, "history")
        writer.begin_partition("2026-12-01")
        writer.write(row)
        artifact_paths.append(writer.commit_partition()[0])
        fingerprints.append(writer.content_sha256)
        writer.finalize()

    assert fingerprints[0] == fingerprints[1]
    assert fingerprints[0] != fingerprints[2]
    reader = LocalJsonlArtifactReader(tmp_path)
    assert (
        fingerprint_rows(
            reader.iter_records(str(artifact_paths[0].relative_to(tmp_path)))
        )
        == fingerprints[0]
    )
