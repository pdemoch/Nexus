import logging
from collections.abc import Iterator

from sqlalchemy import desc, func, insert, inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.core.database import SessionLocal
from app.models import BronzePadronizacaoImport, BronzePadronizacaoImportRow
from app.modules.bronze.application.padronizacao_import import (
    PadronizacaoImportPersistenceError,
    PadronizacaoImportRecord,
    PadronizacaoImportRow,
    PadronizacaoImportRowsPage,
    PadronizacaoRawRow,
)

logger = logging.getLogger(__name__)


class SqlAlchemyPadronizacaoImportRepository:
    BATCH_SIZE = 500

    def __init__(self, session_factory: sessionmaker | None = None) -> None:
        self._session_factory = session_factory or SessionLocal

    def create_import(
        self,
        record: PadronizacaoImportRecord,
        rows: Iterator[PadronizacaoRawRow],
    ) -> None:
        inserted_count = 0
        try:
            with self._session_factory.begin() as session:
                session.add(
                    BronzePadronizacaoImport(
                        import_id=record.import_id,
                        source_filename=record.source_filename,
                        source_sha256=record.source_sha256,
                        artifact_path=record.artifact_path,
                        source_bytes=record.source_bytes,
                        sheet_name=record.sheet_name,
                        headers=record.headers,
                        row_count=record.row_count,
                        imported_at=record.imported_at,
                    )
                )
                session.flush()
                batch = []
                for row in rows:
                    batch.append(
                        {
                            "import_id": record.import_id,
                            "source_row_number": row.source_row_number,
                            "raw_cells": row.raw_cells,
                        }
                    )
                    inserted_count += 1
                    if len(batch) == self.BATCH_SIZE:
                        session.execute(insert(BronzePadronizacaoImportRow), batch)
                        batch.clear()
                if batch:
                    session.execute(insert(BronzePadronizacaoImportRow), batch)
                if inserted_count != record.row_count:
                    logger.error(
                        "Contagem de linhas brutas inconsistente: "
                        "import_id=%s esperado=%s gravado=%s",
                        record.import_id,
                        record.row_count,
                        inserted_count,
                    )
                    raise PadronizacaoImportPersistenceError(
                        "A quantidade de linhas brutas não corresponde ao manifesto."
                    )
        except SQLAlchemyError as error:
            original_error = getattr(error, "orig", None)
            diagnostics = getattr(original_error, "diag", None)
            logger.error(
                "Falha ao persistir importação bruta da Padronização: "
                "import_id=%s error_type=%s sqlstate=%s constraint=%s",
                record.import_id,
                type(error).__name__,
                getattr(original_error, "pgcode", None),
                getattr(diagnostics, "constraint_name", None),
            )
            raise PadronizacaoImportPersistenceError(
                "Não foi possível registrar a planilha bruta no banco de dados."
            ) from error

    def list_artifact_paths(self) -> set[str]:
        with self._session_factory() as session:
            return set(
                session.scalars(
                    select(BronzePadronizacaoImport.artifact_path)
                )
            )

    def has_import_schema(self) -> bool:
        with self._session_factory() as session:
            return inspect(session.get_bind()).has_table(
                BronzePadronizacaoImport.__tablename__
            )

    def list_imports(self, limit: int) -> list[PadronizacaoImportRecord]:
        with self._session_factory() as session:
            imports = session.scalars(
                select(BronzePadronizacaoImport)
                .order_by(
                    desc(BronzePadronizacaoImport.imported_at),
                    desc(BronzePadronizacaoImport.import_id),
                )
                .limit(limit)
            ).all()
            return [
                PadronizacaoImportRecord(
                    import_id=item.import_id,
                    source_filename=item.source_filename,
                    source_sha256=item.source_sha256,
                    artifact_path=item.artifact_path,
                    source_bytes=item.source_bytes,
                    sheet_name=item.sheet_name,
                    headers=item.headers,
                    row_count=item.row_count,
                    imported_at=item.imported_at,
                )
                for item in imports
            ]

    def list_import_rows(
        self,
        import_id: str,
        offset: int,
        limit: int,
    ) -> PadronizacaoImportRowsPage | None:
        with self._session_factory() as session:
            record = session.get(BronzePadronizacaoImport, import_id)
            if record is None:
                return None

            total_rows = session.scalar(
                select(func.count())
                .select_from(BronzePadronizacaoImportRow)
                .where(BronzePadronizacaoImportRow.import_id == import_id)
            )
            rows = session.scalars(
                select(BronzePadronizacaoImportRow)
                .where(BronzePadronizacaoImportRow.import_id == import_id)
                .order_by(BronzePadronizacaoImportRow.source_row_number)
                .offset(offset)
                .limit(limit)
            ).all()
            return PadronizacaoImportRowsPage(
                import_id=record.import_id,
                source_filename=record.source_filename,
                headers=record.headers,
                total_rows=int(total_rows or 0),
                offset=offset,
                limit=limit,
                rows=[
                    PadronizacaoImportRow(
                        source_row_number=row.source_row_number,
                        raw_cells=row.raw_cells,
                    )
                    for row in rows
                ],
            )
