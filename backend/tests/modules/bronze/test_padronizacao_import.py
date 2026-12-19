import hashlib
import os
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base, BronzePadronizacaoImportRow
from app.modules.bronze.application import padronizacao_import
from app.modules.bronze.application.padronizacao_import import (
    InvalidPadronizacaoWorkbook,
    PadronizacaoImportPersistenceError,
    PadronizacaoWorkbookImportService,
    PadronizacaoWorkbookTooLarge,
)
from app.modules.bronze.infrastructure.persistence.padronizacao_import_repository import (
    SqlAlchemyPadronizacaoImportRepository,
)
from app.modules.bronze.infrastructure.storage.orphaned_artifact_collector import (
    BronzeOrphanedArtifactCollector,
)


def _database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def _workbook_bytes(sheet_name="Plano de paletização") -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = sheet_name
    worksheet.append(["CÓDIGO", "DESCRIÇÃO", "QUANTIDADE\n(Unids./Caixa)"])
    worksheet.append(["410090260", "Produto ativo", 12])
    worksheet.append(["410080395", None, 6])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_import_repository_detects_missing_schema_without_querying_it():
    engine = create_engine("sqlite://")
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    try:
        repository = SqlAlchemyPadronizacaoImportRepository(sessions)
        assert repository.has_import_schema() is False
    finally:
        engine.dispose()


def test_import_preserves_original_workbook_and_raw_cells(tmp_path):
    engine, sessions = _database()
    repository = SqlAlchemyPadronizacaoImportRepository(sessions)
    service = PadronizacaoWorkbookImportService(repository, tmp_path)
    source = _workbook_bytes()
    imported_at = datetime(2026, 12, 16, tzinfo=timezone.utc)

    try:
        record = service.import_workbook(
            filename="C:\\Users\\user\\Padronização.xlsx",
            upload=BytesIO(source),
            imported_at=imported_at,
        )

        with sessions() as session:
            rows = session.scalars(
                select(BronzePadronizacaoImportRow).order_by(
                    BronzePadronizacaoImportRow.source_row_number
                )
            ).all()

        assert record.source_filename == "Padronização.xlsx"
        assert record.row_count == 2
        assert record.sheet_name == "Plano de paletização"
        assert record.source_bytes == len(source)
        assert record.source_sha256 == hashlib.sha256(source).hexdigest()
        assert (tmp_path / record.artifact_path).read_bytes() == source
        assert [row.source_row_number for row in rows] == [2, 3]
        assert rows[0].raw_cells == [
            {"type": "s", "value": "410090260"},
            {"type": "s", "value": "Produto ativo"},
            {"type": "n", "value": 12},
        ]
        assert rows[1].raw_cells[1] == {"type": "n", "value": None}
        listed = service.list_imports(10)
        assert [item.import_id for item in listed] == [record.import_id]
        page = service.list_import_rows(record.import_id, offset=1, limit=1)
        assert page is not None
        assert page.total_rows == 2
        assert page.rows[0].source_row_number == 3
        assert service.list_import_rows("missing-import", 0, 10) is None
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_import_rolls_back_rows_and_removes_artifact_after_database_failure(
    tmp_path,
    caplog,
):
    engine, sessions = _database()
    service = PadronizacaoWorkbookImportService(
        SqlAlchemyPadronizacaoImportRepository(sessions),
        tmp_path,
    )

    def fail_raw_row_insert(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        if "INSERT INTO bronze_padronizacao_import_row" in statement:
            from sqlalchemy.exc import IntegrityError

            raise IntegrityError(
                statement,
                parameters,
                RuntimeError("injected database failure"),
            )

    event.listen(engine, "before_cursor_execute", fail_raw_row_insert)
    try:
        with pytest.raises(PadronizacaoImportPersistenceError):
            service.import_workbook(
                filename="Padronização.xlsx",
                upload=BytesIO(_workbook_bytes()),
                imported_at=datetime.now(timezone.utc),
            )
        assert "Falha ao persistir importação bruta" in caplog.text
        assert "Produto ativo" not in caplog.text
        event.remove(engine, "before_cursor_execute", fail_raw_row_insert)

        assert service.list_imports(10) == []
        assert list((tmp_path / "reference" / "padronizacao").glob("import=*.xlsx")) == []
        with sessions() as session:
            assert session.scalars(select(BronzePadronizacaoImportRow)).all() == []
    finally:
        if event.contains(engine, "before_cursor_execute", fail_raw_row_insert):
            event.remove(engine, "before_cursor_execute", fail_raw_row_insert)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_import_preserves_database_error_if_artifact_cleanup_fails(
    tmp_path,
    monkeypatch,
):
    engine, sessions = _database()
    service = PadronizacaoWorkbookImportService(
        SqlAlchemyPadronizacaoImportRepository(sessions),
        tmp_path,
    )

    def fail_raw_row_insert(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        if "INSERT INTO bronze_padronizacao_import_row" in statement:
            raise SQLAlchemyError("injected database failure")

    original_unlink = Path.unlink

    def fail_published_artifact_cleanup(path, *args, **kwargs):
        if path.name.startswith("import="):
            raise OSError("injected cleanup failure")
        return original_unlink(path, *args, **kwargs)

    event.listen(engine, "before_cursor_execute", fail_raw_row_insert)
    monkeypatch.setattr(
        padronizacao_import.Path,
        "unlink",
        fail_published_artifact_cleanup,
    )
    try:
        with pytest.raises(PadronizacaoImportPersistenceError):
            service.import_workbook(
                filename="Padronização.xlsx",
                upload=BytesIO(_workbook_bytes()),
                imported_at=datetime.now(timezone.utc),
            )
        artifact = next(
            (tmp_path / "reference" / "padronizacao").glob("import=*.xlsx")
        )
        monkeypatch.setattr(padronizacao_import.Path, "unlink", original_unlink)

        old_time = (datetime.now(timezone.utc) - timedelta(days=2)).timestamp()
        os.utime(artifact, (old_time, old_time))
        removed_count = BronzeOrphanedArtifactCollector(tmp_path).collect(
            referenced_paths=set(),
            active_artifact_ids=set(),
            now=datetime.now(timezone.utc),
        )
        assert removed_count == 1
        assert not artifact.exists()
    finally:
        event.remove(engine, "before_cursor_execute", fail_raw_row_insert)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_import_rejects_workbooks_with_wrong_sheet_without_publishing(tmp_path):
    engine, sessions = _database()
    service = PadronizacaoWorkbookImportService(
        SqlAlchemyPadronizacaoImportRepository(sessions),
        tmp_path,
    )

    try:
        with pytest.raises(InvalidPadronizacaoWorkbook, match="aba"):
            service.import_workbook(
                filename="Padronização.xlsx",
                upload=BytesIO(_workbook_bytes("Outra aba")),
                imported_at=datetime.now(timezone.utc),
            )

        assert list((tmp_path / "reference" / "padronizacao").iterdir()) == []
        assert service.list_imports(10) == []
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_import_rejects_non_xlsx_and_oversized_upload(tmp_path, monkeypatch):
    engine, sessions = _database()
    service = PadronizacaoWorkbookImportService(
        SqlAlchemyPadronizacaoImportRepository(sessions),
        tmp_path,
    )

    try:
        with pytest.raises(InvalidPadronizacaoWorkbook, match=".xlsx"):
            service.import_workbook(
                filename="Padronização.csv",
                upload=BytesIO(b"not an excel workbook"),
                imported_at=datetime.now(timezone.utc),
            )

        monkeypatch.setattr(padronizacao_import, "MAX_PADRONIZACAO_UPLOAD_BYTES", 8)
        with pytest.raises(PadronizacaoWorkbookTooLarge, match="25 MB"):
            service.import_workbook(
                filename="Padronização.xlsx",
                upload=BytesIO(b"012345678"),
                imported_at=datetime.now(timezone.utc),
            )
        assert service.list_imports(10) == []
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()
