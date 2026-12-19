import logging
import shutil
from datetime import datetime, timedelta, timezone
from itertools import chain
from pathlib import Path

logger = logging.getLogger(__name__)


class BronzeOrphanedArtifactCollector:
    def __init__(
        self,
        data_dir: Path,
        grace_period: timedelta = timedelta(hours=24),
    ) -> None:
        if grace_period < timedelta(0):
            raise ValueError("O período de segurança não pode ser negativo.")
        self._data_dir = data_dir
        self._grace_period = grace_period

    def collect(
        self,
        referenced_paths: set[str],
        active_artifact_ids: set[str],
        now: datetime | None = None,
        include_reference_artifacts: bool = True,
    ) -> int:
        data_root = self._data_dir.resolve()
        if not data_root.exists():
            return 0

        current_time = now or datetime.now(timezone.utc)
        if current_time.tzinfo is None:
            raise ValueError("A data de coleta deve incluir fuso horário.")
        cutoff = current_time.timestamp() - self._grace_period.total_seconds()
        normalized_references = {
            reference.replace("\\", "/")
            for reference in referenced_paths
        }
        removed_count = 0

        for report_dir in data_root.glob("report=*"):
            if report_dir.is_symlink() or not report_dir.is_dir():
                continue
            for staging_dir in report_dir.glob(".staging-*"):
                if staging_dir.is_symlink() or not staging_dir.is_dir():
                    continue
                run_id = staging_dir.name.removeprefix(".staging-")
                if not run_id or run_id in active_artifact_ids:
                    continue
                try:
                    resolved = staging_dir.resolve(strict=True)
                    resolved.relative_to(data_root)
                    entries = list(resolved.rglob("*"))
                    if any(entry.is_symlink() for entry in entries):
                        continue
                    modified_at = max(
                        path.stat().st_mtime
                        for path in (resolved, *entries)
                    )
                except FileNotFoundError:
                    continue
                except ValueError:
                    logger.warning(
                        "Ignorando diretório de staging fora do diretório de dados: %s",
                        staging_dir,
                    )
                    continue
                except OSError:
                    logger.warning(
                        "Não foi possível inspecionar diretório de staging: %s",
                        staging_dir,
                        exc_info=True,
                    )
                    continue

                if modified_at >= cutoff:
                    continue

                try:
                    staged_file_count = sum(
                        1 for entry in entries if entry.is_file()
                    )
                    shutil.rmtree(resolved)
                except FileNotFoundError:
                    continue
                except OSError:
                    logger.warning(
                        "Não foi possível remover staging órfão: %s",
                        staging_dir,
                        exc_info=True,
                    )
                    continue
                removed_count += staged_file_count

            for artifact in report_dir.glob("*.run=*.jsonl.gz"):
                if artifact.is_symlink() or not artifact.is_file():
                    continue
                try:
                    resolved = artifact.resolve(strict=True)
                    relative_path = resolved.relative_to(data_root).as_posix()
                    modified_at = resolved.stat().st_mtime
                except FileNotFoundError:
                    continue
                except ValueError:
                    logger.warning(
                        "Ignorando artefato fora do diretório de dados: %s",
                        artifact,
                    )
                    continue
                except OSError:
                    logger.warning(
                        "Não foi possível inspecionar artefato: %s",
                        artifact,
                        exc_info=True,
                    )
                    continue

                if relative_path in normalized_references or modified_at >= cutoff:
                    continue
                if any(
                    f".run={run_id}." in artifact.name
                    for run_id in active_artifact_ids
                ):
                    continue

                try:
                    resolved.unlink()
                except FileNotFoundError:
                    continue
                except OSError:
                    logger.warning(
                        "Não foi possível remover artefato órfão: %s",
                        relative_path,
                        exc_info=True,
                    )
                    continue
                removed_count += 1

        if not include_reference_artifacts:
            return removed_count

        reference_root = data_root / "reference"
        padronizacao_dir = reference_root / "padronizacao"
        if (
            reference_root.is_symlink()
            or padronizacao_dir.is_symlink()
            or not padronizacao_dir.is_dir()
        ):
            return removed_count

        for artifact in chain(
            padronizacao_dir.glob("import=*.xlsx"),
            padronizacao_dir.glob(".*.upload.xlsx"),
        ):
            if artifact.is_symlink() or not artifact.is_file():
                continue
            try:
                resolved = artifact.resolve(strict=True)
                relative_path = resolved.relative_to(data_root).as_posix()
                modified_at = resolved.stat().st_mtime
            except FileNotFoundError:
                continue
            except ValueError:
                logger.warning(
                    "Ignorando artefato de referência fora do diretório de dados: %s",
                    artifact,
                )
                continue
            except OSError:
                logger.warning(
                    "Não foi possível inspecionar artefato de referência: %s",
                    artifact,
                    exc_info=True,
                )
                continue

            if relative_path in normalized_references or modified_at >= cutoff:
                continue
            try:
                resolved.unlink()
            except FileNotFoundError:
                continue
            except OSError:
                logger.warning(
                    "Não foi possível remover artefato de referência órfão: %s",
                    relative_path,
                    exc_info=True,
                )
                continue
            removed_count += 1

        return removed_count
