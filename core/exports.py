"""Exports Excel : un classeur propre (en-têtes en gras, largeurs, dates lisibles), sans formule."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from django.http import HttpResponse
from django.utils.functional import Promise
from django.utils.http import content_disposition_header

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _cell_value(value):
    if isinstance(value, Promise):  # libellé traduit au moment de l'export
        return str(value)
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def add_sheet(workbook, title: str, headers: list[str], rows, widths: dict[int, int] | None = None):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    sheet = workbook.create_sheet(str(title)[:31])
    headers = [str(header) for header in headers]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E2F2FB")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    lengths = [len(str(header)) for header in headers]
    for row in rows:
        values = [_cell_value(value) for value in row]
        sheet.append(values)
        for index, value in enumerate(values):
            if index < len(lengths):
                lengths[index] = max(lengths[index], min(len(str(value)) if value is not None else 0, 60))
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            if cell.data_type == "f":  # texte saisi qui commence par « = » : il reste du texte, jamais une formule
                cell.data_type = "s"
            if isinstance(cell.value, datetime):
                cell.number_format = "DD/MM/YYYY HH:MM"
            elif isinstance(cell.value, date):
                cell.number_format = "DD/MM/YYYY"
    for index, length in enumerate(lengths, start=1):
        width = (widths or {}).get(index, length + 3)
        sheet.column_dimensions[get_column_letter(index)].width = max(10, min(width, 70))
    sheet.freeze_panes = "A2"
    return sheet


def new_workbook():
    import openpyxl

    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    return workbook


def workbook_response(workbook, filename: str) -> HttpResponse:
    buffer = BytesIO()
    workbook.save(buffer)
    response = HttpResponse(buffer.getvalue(), content_type=XLSX_TYPE)
    response["Content-Disposition"] = content_disposition_header(as_attachment=True, filename=filename)
    return response


def xlsx_response(filename: str, headers: list[str], rows, title: str = "Données") -> HttpResponse:
    """Un classeur d'une feuille, renvoyé en téléchargement."""
    workbook = new_workbook()
    add_sheet(workbook, title, headers, rows)
    return workbook_response(workbook, filename)
