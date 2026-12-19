"""Local compressed JSONL artifact publication."""

import gzip
import hashlib
import logging
import os
import shutil
from pathlib import Path
from typing import Any

from app.core.settings import settings
from app.modules.bronze.infrastructure.storage.jsonl_fingerprint import (
    canonical_json,
    update_fingerprint_serialized,
)

logger = logging.getLogger(__name__)


class JsonlArtifactWriter:
    def __init__(
        self,
        report_id: int,
        run_id: str,
        retention_policy: str,
        staging_id: str | None = None,
        artifact_id: str | None = None,
    ) -> None:
        self.report_id = report_id
        self.run_id = run_id
        self.artifact_id = artifact_id or run_id
        self.retention_policy = retention_policy
        self.root = settings.data_dir / f"report={report_id}"
        self.root.mkdir(parents=True, exist_ok=True)
        self.staging_root = self.root / f".staging-{staging_id or run_id}"
        self.staging_root.mkdir()
        self._partition_key: str | None = None
        self._staged_path: Path | None = None
        self._last_published_paths: list[Path] = []
        self.published_count = 0
        self._stream = None
        self._partition_hasher: Any | None = None
        self._content_sha256: str | None = None

    def begin_partition(self, partition_key: str) -> None:
        self.close_stream()
        if self._staged_path is not None:
            raise RuntimeError("A partição anterior ainda não foi publicada.")
        self._partition_key = partition_key
        self._staged_path = self.staging_root / (
            f"partition={partition_key}.jsonl.gz"
        )
        self._partition_hasher = hashlib.sha256()
        self._content_sha256 = None
        self._stream = gzip.open(  # noqa: SIM115
            self._staged_path,
            "wt",
            encoding="utf-8",
            newline="\n",
        )

    def write(self, row: dict[str, Any]) -> int:
        if self._stream is None:
            raise RuntimeError("Nenhuma partição está aberta para escrita.")
        encoded = canonical_json(row)
        self._stream.write(encoded)
        self._stream.write("\n")
        if self._partition_hasher is None:
            raise RuntimeError("A partição não possui fingerprint ativo.")
        update_fingerprint_serialized(self._partition_hasher, encoded)
        return len(encoded.encode("utf-8")) + 1

    def commit_partition(self) -> tuple[Path, int]:
        self.close_stream()
        if self._partition_key is None or self._staged_path is None:
            raise RuntimeError("Não há partição aberta para publicação.")
        if self._partition_hasher is None:
            raise RuntimeError("A partição não possui fingerprint ativo.")

        if self.retention_policy == "history":
            final_path = self.root / (
                f"date={self._partition_key}.run={self.artifact_id}.jsonl.gz"
            )
        elif self.retention_policy == "daily_history":
            final_path = self.root / (
                "snapshot_date="
                f"{self._partition_key}.run={self.artifact_id}.jsonl.gz"
            )
        else:
            final_path = self.root / f"current.run={self.artifact_id}.jsonl.gz"

        os.replace(self._staged_path, final_path)
        self._last_published_paths.append(final_path)
        self._last_published_paths = self._last_published_paths[-3:]
        self.published_count += 1
        artifact_size = final_path.stat().st_size
        self._content_sha256 = self._partition_hasher.hexdigest()
        self._partition_key = None
        self._staged_path = None
        self._partition_hasher = None
        return final_path, artifact_size

    @property
    def content_sha256(self) -> str:
        if self._content_sha256 is None:
            raise RuntimeError("Nenhum fingerprint de partição foi calculado.")
        return self._content_sha256

    @staticmethod
    def artifact_reference(path: Path) -> str:
        return str(path.relative_to(settings.data_dir))

    @staticmethod
    def remove_artifact(reference: str) -> None:
        data_root = settings.data_dir.resolve()
        artifact_path = (data_root / reference).resolve()
        try:
            artifact_path.relative_to(data_root)
        except ValueError as error:
            raise ValueError("O artefato a remover está fora do diretório de dados.") from error

        try:
            artifact_path.unlink(missing_ok=True)
        except OSError:
            logger.warning(
                "Não foi possível remover o artefato substituído: %s",
                reference,
                exc_info=True,
            )

    def finalize(self) -> list[Path]:
        self.close_stream()
        if self._staged_path is not None:
            raise RuntimeError("Há uma partição não publicada.")
        self.staging_root.rmdir()
        return self._last_published_paths

    def close_stream(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    def discard_staging(self) -> None:
        self.close_stream()
        if self.staging_root.exists():
            shutil.rmtree(self.staging_root)


