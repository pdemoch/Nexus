from datetime import datetime, timezone
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.dependencies import get_padronizacao_import_service
from app.bootstrap.api import app
from app.models import Base, BronzePadronizacaoImportRow
from app.modules.bronze.application.padronizacao_import import (
    InvalidPadronizacaoWorkbook,
    PadronizacaoImportPersistenceError,
    PadronizacaoImportRecord,
    PadronizacaoWorkbookImportService,
)
from app.modules.bronze.infrastructure.persistence.padronizacao_import_repository import (
    SqlAlchemyPadronizacaoImportRepository,
)


def _workbook_bytes() -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Plano de paletização"
    worksheet.append(["CÓDIGO", "DESCRIÇÃO", "QUANTIDADE"])
    worksheet.append(["410090260", "Produto ativo", 12])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


class FixturePadronizacaoImportService:
    def __init__(self):
        self.record = PadronizacaoImportRecord(
            import_id="f322b00d-4c11-4c7f-9f4d-8a22a55ac311",
            source_filename="Padronização.xlsx",
            source_sha256="a" * 64,
            artifact_path="reference/padronizacao/import=f322.xlsx",
            source_bytes=128,
            sheet_name="Plano de paletização",
            headers=[{"type": "s", "value": "CÓDIGO"}],
            row_count=361,
            imported_at=datetime(2026, 12, 16, tzinfo=timezone.utc),
        )

    def import_workbook(self, filename, upload, imported_at):
        if not filename.endswith(".xlsx"):
            raise InvalidPadronizacaoWorkbook("Envie um arquivo .xlsx.")
        assert upload.read() == b"xlsx contents"
        return self.record

    def list_imports(self, limit):
        assert limit == 20
        return [self.record]

    def list_import_rows(self, import_id, offset, limit):
        assert import_id == self.record.import_id
        assert offset == 0
        assert limit == 50


def test_padronizacao_import_api_uploads_and_lists_bronze_imports():
    app.dependency_overrides[get_padronizacao_import_service] = (
        FixturePadronizacaoImportService
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/bronze/padronizacao/imports",
                files={
                    "file": (
                        "Padronização.xlsx",
                        b"xlsx contents",
                        (
                            "application/vnd.openxmlformats-officedocument."
                            "spreadsheetml.sheet"
                        ),
                    )
                },
            )
            listed = client.get("/api/v1/bronze/padronizacao/imports")
            page = client.get(
                f"/api/v1/bronze/padronizacao/imports/{response.json()['import_id']}/rows"
            )

        assert response.status_code == 201
        assert response.json()["source_filename"] == "Padronização.xlsx"
        assert response.json()["row_count"] == 361
        assert listed.status_code == 200
        assert listed.json()[0]["import_id"] == response.json()["import_id"]
        assert page.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_padronizacao_import_api_persists_raw_workbook_and_rows(tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    service = PadronizacaoWorkbookImportService(
        SqlAlchemyPadronizacaoImportRepository(sessions),
        tmp_path,
    )
    app.dependency_overrides[get_padronizacao_import_service] = lambda: service
    source = _workbook_bytes()
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/bronze/padronizacao/imports",
                files={
                    "file": (
                        "Padronização.xlsx",
                        source,
                        (
                            "application/vnd.openxmlformats-officedocument."
                            "spreadsheetml.sheet"
                        ),
                    )
                },
            )
            listed = client.get("/api/v1/bronze/padronizacao/imports")
            page = client.get(
                f"/api/v1/bronze/padronizacao/imports/{response.json()['import_id']}/rows"
            )

        assert response.status_code == 201
        assert listed.status_code == 200
        imported = response.json()
        assert listed.json()[0]["import_id"] == imported["import_id"]
        assert page.status_code == 200
        assert page.json()["total_rows"] == 1
        assert page.json()["rows"][0]["source_row_number"] == 2
        assert page.json()["rows"][0]["raw_cells"][0]["value"] == "410090260"
        assert (tmp_path / imported["artifact_path"]).read_bytes() == source
        with sessions() as session:
            rows = session.scalars(
                select(BronzePadronizacaoImportRow).where(
                    BronzePadronizacaoImportRow.import_id == imported["import_id"]
                )
            ).all()
        assert len(rows) == 1
        assert rows[0].raw_cells[0] == {"type": "s", "value": "410090260"}
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


class FailingPadronizacaoImportService:
    def import_workbook(self, filename, upload, imported_at):
        raise PadronizacaoImportPersistenceError(
            "Não foi possível registrar a planilha bruta no banco de dados."
        )


def test_padronizacao_import_api_surfaces_persistence_failures_as_server_errors():
    app.dependency_overrides[get_padronizacao_import_service] = (
        FailingPadronizacaoImportService
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/bronze/padronizacao/imports",
                files={"file": ("Padronização.xlsx", b"workbook", "application/octet-stream")},
            )

        assert response.status_code == 500
        assert response.json()["detail"] == (
            "Não foi possível registrar a planilha bruta no banco de dados."
        )
    finally:
        app.dependency_overrides.clear()
