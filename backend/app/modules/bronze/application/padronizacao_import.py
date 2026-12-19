import hashlib
import logging
import math
import os
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterator, Protocol
from uuid import uuid4
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

PADRONIZACAO_SHEET_NAME = "Plano de paletização"
MAX_PADRONIZACAO_UPLOAD_BYTES = 25 * 1024 * 1024
MAX_PADRONIZACAO_ROWS = 100_000
MAX_PADRONIZACAO_COLUMNS = 64
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PadronizacaoImportRecord:
    import_id: str
    source_filename: str
    source_sha256: str
    artifact_path: str
    source_bytes: int
    sheet_name: str
    headers: list[dict[str, Any]]
    row_count: int
    imported_at: datetime


@dataclass(frozen=True)
class PadronizacaoRawRow:
    source_row_number: int
    raw_cells: list[dict[str, Any]]


@dataclass(frozen=True)
class PadronizacaoImportRow:
    source_row_number: int
    raw_cells: list[dict[str, Any]]


@dataclass(frozen=True)
class PadronizacaoImportRowsPage:
    import_id: str
    source_filename: str
    headers: list[dict[str, Any]]
    total_rows: int
    offset: int
    limit: int
    rows: list[PadronizacaoImportRow]


class PadronizacaoImportRepository(Protocol):
    def create_import(
        self,
        record: PadronizacaoImportRecord,
        rows: Iterator[PadronizacaoRawRow],
    ) -> None: ...

    def list_imports(self, limit: int) -> list[PadronizacaoImportRecord]: ...

    def list_import_rows(
        self,
        import_id: str,
        offset: int,
        limit: int,
    ) -> PadronizacaoImportRowsPage | None: ...


class InvalidPadronizacaoWorkbook(ValueError):
    pass


class PadronizacaoWorkbookTooLarge(ValueError):
    pass


class PadronizacaoImportStorageError(RuntimeError):
    pass


class PadronizacaoImportPersistenceError(RuntimeError):
    pass


class PadronizacaoWorkbookImportService:
    def __init__(
        self,
        repository: PadronizacaoImportRepository,
        data_dir: Path,
    ) -> None:
        self._repository = repository
        self._data_dir = data_dir.resolve()

    def import_workbook(
        self,
        filename: str,
        upload: BinaryIO,
        imported_at: datetime,
    ) -> PadronizacaoImportRecord:
        source_filename = self._safe_filename(filename)
        if PurePosixPath(source_filename).suffix.casefold() != ".xlsx":
            raise InvalidPadronizacaoWorkbook(
                "Envie a planilha no formato .xlsx."
            )

        import_id = str(uuid4())
        artifact_directory = self._data_dir / "reference" / "padronizacao"
        temporary_path = artifact_directory / f".{import_id}.upload.xlsx"
        artifact_path = artifact_directory / f"import={import_id}.xlsx"
        published = False
        persisted = False

        try:
            artifact_directory.mkdir(parents=True, exist_ok=True)
            source_bytes, source_sha256 = self._stage_upload(upload, temporary_path)
            headers, row_count = self._inspect_workbook(temporary_path)
            if row_count == 0:
                raise InvalidPadronizacaoWorkbook(
                    "A planilha não contém linhas de dados."
                )

            os.replace(temporary_path, artifact_path)
            published = True
            record = PadronizacaoImportRecord(
                import_id=import_id,
                source_filename=source_filename,
                source_sha256=source_sha256,
                artifact_path=artifact_path.relative_to(
                    self._data_dir
                ).as_posix(),
                source_bytes=source_bytes,
                sheet_name=PADRONIZACAO_SHEET_NAME,
                headers=headers,
                row_count=row_count,
                imported_at=imported_at,
            )
            self._repository.create_import(
                record,
                self._iter_raw_rows(artifact_path),
            )
            persisted = True
            return record
        except OSError as error:
            raise PadronizacaoImportStorageError(
                "Não foi possível gravar o arquivo bruto da Padronização."
            ) from error
        finally:
            self._remove_artifact(temporary_path)
            if published and not persisted:
                self._remove_artifact(artifact_path)

    def list_imports(self, limit: int) -> list[PadronizacaoImportRecord]:
        return self._repository.list_imports(limit)

    def list_import_rows(
        self,
        import_id: str,
        offset: int,
        limit: int,
    ) -> PadronizacaoImportRowsPage | None:
        return self._repository.list_import_rows(import_id, offset, limit)

    @staticmethod
    def _safe_filename(filename: str) -> str:
        safe_name = PurePosixPath(filename.replace("\\", "/")).name
        if not safe_name or safe_name in {".", ".."}:
            raise InvalidPadronizacaoWorkbook(
                "O arquivo enviado precisa ter um nome válido."
            )
        return safe_name[:255]

    @staticmethod
    def _remove_artifact(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning(
                "Não foi possível limpar artefato da importação Padronização: %s",
                path,
                exc_info=True,
            )

    @staticmethod
    def _stage_upload(upload: BinaryIO, destination: Path) -> tuple[int, str]:
        source_bytes = 0
        hasher = hashlib.sha256()
        try:
            with destination.open("wb") as stream:
                while chunk := upload.read(1024 * 1024):
                    source_bytes += len(chunk)
                    if source_bytes > MAX_PADRONIZACAO_UPLOAD_BYTES:
                        raise PadronizacaoWorkbookTooLarge(
                            "O arquivo excede o limite de 25 MB."
                        )
                    hasher.update(chunk)
                    stream.write(chunk)
        except OSError as error:
            raise PadronizacaoImportStorageError(
                "Não foi possível receber o arquivo da Padronização."
            ) from error

        if source_bytes == 0:
            raise InvalidPadronizacaoWorkbook("O arquivo enviado está vazio.")
        return source_bytes, hasher.hexdigest()

    @classmethod
    def _inspect_workbook(
        cls,
        path: Path,
    ) -> tuple[list[dict[str, Any]], int]:
        workbook = cls._open_workbook(path)
        try:
            if PADRONIZACAO_SHEET_NAME not in workbook.sheetnames:
                raise InvalidPadronizacaoWorkbook(
                    f"A planilha precisa conter a aba "
                    f"'{PADRONIZACAO_SHEET_NAME}'."
                )

            worksheet = workbook[PADRONIZACAO_SHEET_NAME]
            row_iterator = worksheet.iter_rows(values_only=False)
            header_row = next(row_iterator, None)
            if not header_row:
                raise InvalidPadronizacaoWorkbook(
                    "A aba de Padronização não contém cabeçalhos."
                )
            if len(header_row) > MAX_PADRONIZACAO_COLUMNS:
                raise InvalidPadronizacaoWorkbook(
                    "A planilha excede o limite de 64 colunas."
                )

            headers = [cls._serialize_cell(cell) for cell in header_row]
            if not any(
                cell["value"] == "CÓDIGO"
                for cell in headers
            ):
                raise InvalidPadronizacaoWorkbook(
                    "A aba precisa conter a coluna CÓDIGO."
                )

            row_count = 0
            for row in row_iterator:
                if len(row) > MAX_PADRONIZACAO_COLUMNS:
                    raise InvalidPadronizacaoWorkbook(
                        "A planilha excede o limite de 64 colunas."
                    )
                if any(cell.value is not None for cell in row):
                    row_count += 1
                    if row_count > MAX_PADRONIZACAO_ROWS:
                        raise InvalidPadronizacaoWorkbook(
                            "A planilha excede o limite de 100.000 linhas."
                        )
            return headers, row_count
        finally:
            workbook.close()

    @classmethod
    def _iter_raw_rows(cls, path: Path) -> Iterator[PadronizacaoRawRow]:
        workbook = cls._open_workbook(path)
        try:
            worksheet = workbook[PADRONIZACAO_SHEET_NAME]
            for source_row_number, row in enumerate(
                worksheet.iter_rows(min_row=2, values_only=False),
                start=2,
            ):
                if not any(cell.value is not None for cell in row):
                    continue
                yield PadronizacaoRawRow(
                    source_row_number=source_row_number,
                    raw_cells=[cls._serialize_cell(cell) for cell in row],
                )
        finally:
            workbook.close()

    @staticmethod
    def _open_workbook(path: Path):
        try:
            return load_workbook(
                path,
                read_only=True,
                data_only=False,
            )
        except (BadZipFile, InvalidFileException, KeyError, ValueError) as error:
            raise InvalidPadronizacaoWorkbook(
                "O arquivo não é uma planilha .xlsx válida."
            ) from error

    @staticmethod
    def _serialize_cell(cell) -> dict[str, Any]:
        value = cell.value
        if isinstance(value, (datetime, date, time)):
            serialized_value: Any = value.isoformat()
        elif isinstance(value, bool) or value is None or isinstance(
            value, (str, int)
        ):
            serialized_value = value
        elif isinstance(value, float) and math.isfinite(value):
            serialized_value = value
        else:
            raise InvalidPadronizacaoWorkbook(
                "A planilha contém um tipo de célula não suportado."
            )
        return {
            "type": cell.data_type,
            "value": serialized_value,
        }
