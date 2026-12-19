import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.bronze.infrastructure.storage.orphaned_artifact_collector import (
    BronzeOrphanedArtifactCollector,
)


def test_collector_removes_only_stale_unreferenced_run_artifacts(tmp_path):
    now = datetime.now(timezone.utc)
    report_dir = tmp_path / "report=150"
    report_dir.mkdir()

    stale_orphan = report_dir / "date=2021-01-01.run=orphan.jsonl.gz"
    referenced = report_dir / "date=2021-01-02.run=stored.jsonl.gz"
    active = report_dir / "date=2021-01-03.run=active-run.jsonl.gz"
    recent = report_dir / "current.run=recent.jsonl.gz"
    legacy = report_dir / "current.jsonl.gz"
    for path in (stale_orphan, referenced, active, recent, legacy):
        path.write_bytes(b"artifact")

    stale_staging = report_dir / ".staging-stale-run"
    active_staging = report_dir / ".staging-active-run"
    recent_staging = report_dir / ".staging-recent-run"
    for staging_dir in (stale_staging, active_staging, recent_staging):
        staging_dir.mkdir()
        (staging_dir / "partition=2021-01-04.jsonl.gz").write_bytes(b"staged")

    stale_time = (now - timedelta(days=2)).timestamp()
    for path in (stale_orphan, referenced, active, legacy):
        os.utime(path, (stale_time, stale_time))
    for path in (stale_staging, stale_staging / "partition=2021-01-04.jsonl.gz"):
        os.utime(path, (stale_time, stale_time))

    collector = BronzeOrphanedArtifactCollector(tmp_path)
    removed_count = collector.collect(
        referenced_paths={
            str(Path("report=150") / referenced.name),
        },
        active_artifact_ids={"active-run"},
        now=now,
    )

    assert removed_count == 2
    assert not stale_orphan.exists()
    assert not stale_staging.exists()
    assert referenced.exists()
    assert active.exists()
    assert recent.exists()
    assert legacy.exists()
    assert active_staging.exists()
    assert recent_staging.exists()


def test_collector_removes_stale_reference_orphans_but_keeps_imported_files(
    tmp_path,
):
    now = datetime.now(timezone.utc)
    reference_dir = tmp_path / "reference" / "padronizacao"
    reference_dir.mkdir(parents=True)

    stale_orphan = reference_dir / "import=orphan.xlsx"
    stale_upload = reference_dir / ".stale.upload.xlsx"
    referenced = reference_dir / "import=stored.xlsx"
    recent = reference_dir / "import=recent.xlsx"
    for path in (stale_orphan, stale_upload, referenced, recent):
        path.write_bytes(b"workbook")

    stale_time = (now - timedelta(days=2)).timestamp()
    for path in (stale_orphan, stale_upload, referenced):
        os.utime(path, (stale_time, stale_time))

    collector = BronzeOrphanedArtifactCollector(tmp_path)
    removed_count = collector.collect(
        referenced_paths={
            "reference/padronizacao/import=stored.xlsx",
        },
        active_artifact_ids=set(),
        now=now,
    )

    assert removed_count == 2
    assert not stale_orphan.exists()
    assert not stale_upload.exists()
    assert referenced.exists()
    assert recent.exists()


def test_collector_skips_reference_files_before_the_import_schema_exists(
    tmp_path,
):
    reference_dir = tmp_path / "reference" / "padronizacao"
    reference_dir.mkdir(parents=True)
    orphan = reference_dir / "import=unregistered.xlsx"
    orphan.write_bytes(b"workbook")

    removed_count = BronzeOrphanedArtifactCollector(tmp_path).collect(
        referenced_paths=set(),
        active_artifact_ids=set(),
        include_reference_artifacts=False,
    )

    assert removed_count == 0
    assert orphan.exists()
