from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.api.v1.dependencies import get_padronizacao_import_service
from app.modules.bronze.application.padronizacao_import import (
    InvalidPadronizacaoWorkbook,
    PadronizacaoImportPersistenceError,
    PadronizacaoImportRecord,
    PadronizacaoImportStorageError,
    PadronizacaoWorkbookImportService,
    PadronizacaoWorkbookTooLarge,
)

router = APIRouter(prefix="/api/v1/bronze", tags=["bronze"])


@router.get("/padronizacao/imports")
def list_padronizacao_imports(
    limit: int = Query(default=20, ge=1, le=100),
    service: PadronizacaoWorkbookImportService = Depends(
        get_padronizacao_import_service
    ),
):
    return [_import_payload(item) for item in service.list_imports(limit)]


@router.get("/padronizacao/imports/{import_id}/rows")
def list_padronizacao_import_rows(
    import_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    service: PadronizacaoWorkbookImportService = Depends(
        get_padronizacao_import_service
    ),
):
    page = service.list_import_rows(import_id, offset, limit)
    if page is None:
        raise HTTPException(
            status_code=404,
            detail="Importação da Padronização não encontrada.",
        )
    return asdict(page)


@router.post("/padronizacao/imports", status_code=201)
def import_padronizacao_workbook(
    file: UploadFile = File(...),
    service: PadronizacaoWorkbookImportService = Depends(
        get_padronizacao_import_service
    ),
):
    try:
        record = service.import_workbook(
            filename=file.filename or "",
            upload=file.file,
            imported_at=datetime.now(timezone.utc),
        )
    except InvalidPadronizacaoWorkbook as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except PadronizacaoWorkbookTooLarge as error:
        raise HTTPException(status_code=413, detail=str(error)) from error
    except PadronizacaoImportStorageError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    except PadronizacaoImportPersistenceError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    return _import_payload(record)


def _import_payload(record: PadronizacaoImportRecord) -> dict:
    return asdict(record)
