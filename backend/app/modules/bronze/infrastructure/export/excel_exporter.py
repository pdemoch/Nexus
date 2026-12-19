import json
import os
import tempfile
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from app.modules.bronze.application.datasets import (
    ArtifactReader,
    ArtifactSchemaMismatch,
    ExcelCellTooLong,
    PartitionInfo,
)


class StreamingExcelExporter:
    _MAXIMUM_SHEET_ROWS = 1_048_576
    _MAXIMUM_CELL_LENGTH = 32_767

    def __init__(self, artifact_reader: ArtifactReader) -> None:
        self._artifact_reader = artifact_reader

    def export(
        self,
        report_id: int,
        partitions: list[PartitionInfo],
        columns: list[str],
    ) -> Path:
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f"nexus2-report-{report_id}-",
            suffix=".xlsx",
        )
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        workbook = Workbook(write_only=True)
        worksheet = None
        sheet_number = 0
        rows_in_sheet = 0
        ready = False
        headers = ["data_extracao", *columns]

        try:
            def create_sheet():
                nonlocal worksheet, sheet_number, rows_in_sheet
                sheet_number += 1
                worksheet = workbook.create_sheet(title=f"Dados {sheet_number}")
                worksheet.append(headers)
                rows_in_sheet = 1

            create_sheet()
            for partition in partitions:
                for record in self._artifact_reader.iter_records(
                    partition.artifact_path
                ):
                    unexpected_columns = set(record) - set(columns)
                    if unexpected_columns:
                        raise ArtifactSchemaMismatch(
                            "O esquema registrado não contém todos os campos "
                            "presentes no arquivo bruto."
                        )
                    if rows_in_sheet >= self._MAXIMUM_SHEET_ROWS:
                        create_sheet()

                    values = [
                        partition.partition_key,
                        *(self._excel_cell_value(record.get(column)) for column in columns),
                    ]
                    cells = []
                    for value in values:
                        if (
                            isinstance(value, str)
                            and len(value) > self._MAXIMUM_CELL_LENGTH
                        ):
                            raise ExcelCellTooLong(
                                "Um campo excede o limite de caracteres por "
                                "célula do Excel; use os arquivos brutos."
                            )
                        cell = WriteOnlyCell(worksheet, value=value)
                        if isinstance(value, str):
                            cell.data_type = "s"
                        cells.append(cell)
                    worksheet.append(cells)
                    rows_in_sheet += 1

            workbook.save(temporary_path)
            ready = True
        finally:
            if not ready and temporary_path.exists():
                temporary_path.unlink()

        return temporary_path

    @staticmethod
    def _excel_cell_value(value: Any) -> Any:
        if isinstance(value, (dict, list)):
            return json.dumps(
                value,
                ensure_ascii=False,
                separators=(",", ":"),
                default=str,
            )
        return value
