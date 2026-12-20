"""Excel export of one filtered reference, independent of UI pagination."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import xlsxwriter
from dictionary_nexus import describe


def typed(value, kind):
    if isinstance(value, str) and value:
        try:
            if kind == "DATE":
                return date.fromisoformat(value.strip())
            if kind == "DECIMAL":
                return Decimal(value.strip())
        except (ValueError, InvalidOperation):
            return value
    return value


def write_book(output, cursor, fields, layer):
    options = {
        "constant_memory": True,
        "strings_to_formulas": False,
        "strings_to_urls": False,
    }
    with xlsxwriter.Workbook(str(output), options) as book:
        heading = book.add_format(
            {"bold": True, "bg_color": "#102A49", "font_color": "#74EEDD"}
        )
        day = book.add_format({"num_format": "dd/mm/yyyy"})
        stamp = book.add_format({"num_format": "dd/mm/yyyy hh:mm:ss"})
        number = book.add_format({"num_format": "#,##0.00########"})
        kinds = [
            describe(f["name"])[1] if layer == "bronze" else f["type"] for f in fields
        ]
        names = [f["name"] for f in fields]
        sheet = None
        row = 0
        while batch := cursor.fetchmany(500):
            for values in batch:
                if row == 1048576:
                    sheet.autofilter(0, 0, row - 1, len(names) - 1)
                    row = 0
                if row == 0:
                    sheet = book.add_worksheet(f"Dados {len(book.worksheets()) + 1}")
                    sheet.freeze_panes(1, 0)
                    sheet.write_row(0, 0, names, heading)
                    for i, name in enumerate(names):
                        sheet.set_column(i, i, max(22, len(name) + 5))
                    row = 1
                for i, raw in enumerate(values):
                    value = typed(raw, kinds[i])
                    style = None
                    if isinstance(value, datetime):
                        style = stamp
                        value = value.replace(tzinfo=None)
                    elif isinstance(value, date):
                        style = day
                    elif isinstance(value, Decimal):
                        if (
                            not value.is_finite()
                            or len(value.as_tuple().digits) > 15
                            and len(value.normalize().as_tuple().digits) > 15
                        ):
                            value = str(raw)
                        else:
                            style = number
                    elif isinstance(value, float):
                        style = number
                    elif isinstance(value, int) and abs(value) >= 10**15:
                        value = str(value)
                    sheet.write(row, i, value, style)
                row += 1
        if row:
            sheet.autofilter(0, 0, row - 1, len(names) - 1)
