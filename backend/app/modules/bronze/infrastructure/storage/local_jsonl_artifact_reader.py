import gzip
import json
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from app.modules.bronze.application.datasets import ArtifactUnavailable


class LocalJsonlArtifactReader:
    def __init__(self, root: Path, exact_numbers: bool = False) -> None:
        self._root = root.resolve()
        self._exact_numbers = exact_numbers

    def iter_records(self, artifact_path: str) -> Iterator[dict[str, Any]]:
        path = self._resolve_path(artifact_path)
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                if self._exact_numbers:
                    record = json.loads(
                        line,
                        parse_float=Decimal,
                        parse_int=Decimal,
                    )
                else:
                    record = json.loads(line)
                if not isinstance(record, dict):
                    raise ArtifactUnavailable(
                        "O arquivo bruto contém um registro JSON que não é objeto."
                    )
                yield record

    def _resolve_path(self, relative_path: str) -> Path:
        path = (self._root / relative_path).resolve()
        try:
            path.relative_to(self._root)
        except ValueError as error:
            raise ArtifactUnavailable(
                "O caminho do artefato está fora do armazenamento configurado."
            ) from error
        if not path.is_file():
            raise ArtifactUnavailable(
                "O arquivo bruto registrado não foi encontrado no disco."
            )
        return path
