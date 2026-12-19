import pytest

from app.modules.bronze.application.datasets import ArtifactUnavailable
from app.modules.bronze.infrastructure.storage.local_jsonl_artifact_reader import (
    LocalJsonlArtifactReader,
)


def test_artifact_reader_rejects_paths_outside_the_configured_root(tmp_path):
    reader = LocalJsonlArtifactReader(tmp_path)

    with pytest.raises(ArtifactUnavailable, match="fora do armazenamento"):
        list(reader.iter_records("../outside.jsonl.gz"))


def test_artifact_reader_reports_missing_registered_artifact(tmp_path):
    reader = LocalJsonlArtifactReader(tmp_path)

    with pytest.raises(ArtifactUnavailable, match="não foi encontrado"):
        list(reader.iter_records("report=150/missing.jsonl.gz"))
