"""Documents Word aux couleurs de ConvergeFood : logo, titres bleu nuit, tableaux à en-tête bleu clair.

Utilisé par les notes que l'application produit (note de situation) ; même présentation que les guides de `docs/`.
"""
from __future__ import annotations

from io import BytesIO

from django.conf import settings
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DEEP = RGBColor(0x0B, 0x4A, 0x6E)
MUTED = RGBColor(0x5E, 0x6E, 0x66)
HEADER_FILL = "E2F2FB"
FONT = "Arial"
LOGO_WIDTH_CM = 5.5
TYPO = ((" :", "\u00a0:"), (" ;", "\u00a0;"), (" ?", "\u00a0?"), (" !", "\u00a0!"), (" %", "\u00a0%"),
        ("« ", "«\u00a0"), (" »", "\u00a0»"))


def fr(text: str) -> str:
    """Typographie française : espace insécable avant « : ; ? ! % » et dans les guillemets."""
    for plain, nbsp in TYPO:
        text = text.replace(plain, nbsp)
    return text


def logo_path():
    path = settings.BASE_DIR / "docs" / "logo" / "convergefood-logo.png"
    return path if path.exists() else None


def new_document(title: str, subtitle: str, footer: str) -> Document:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(2)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = FONT, Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    for name, size in (("Title", 24), ("Heading 1", 15), ("Heading 2", 12.5)):
        style = document.styles[name]
        style.font.name, style.font.size, style.font.bold = FONT, Pt(size), True
        style.font.color.rgb = DEEP
        style.paragraph_format.space_before = Pt(14 if name != "Title" else 0)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.keep_with_next = True
    document.styles["List Bullet"].font.name = FONT
    line = section.footer.paragraphs[0]
    line.text = fr(footer)
    line.runs[0].font.size, line.runs[0].font.color.rgb = Pt(8.5), MUTED
    logo = logo_path()
    if logo is not None:
        document.add_picture(str(logo), width=Cm(LOGO_WIDTH_CM))
    document.add_paragraph(fr(title), style="Title")
    run = document.add_paragraph().add_run(fr(subtitle))
    run.font.color.rgb, run.font.size = MUTED, Pt(11)
    return document


def heading(document, text: str, level: int = 1) -> None:
    document.add_heading(fr(text), level=level)


def para(document, text: str, bold_start: str = ""):
    paragraph = document.add_paragraph()
    if bold_start:
        paragraph.add_run(fr(bold_start)).bold = True
    paragraph.add_run(fr(text))
    return paragraph


def bullets(document, items) -> None:
    """Liste à puces ; un élément (début en gras, suite) met son début en gras."""
    for item in items:
        paragraph = document.add_paragraph(style="List Bullet")
        if isinstance(item, tuple):
            paragraph.add_run(fr(item[0])).bold = True
            paragraph.add_run(fr(item[1]))
        else:
            paragraph.add_run(fr(item))


def _shade(cell, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def table(document, header, rows, widths_cm, font_size: float = 9.5):
    """Tableau aux largeurs fixées, en-tête bleu clair répété sur chaque page."""
    grid = document.add_table(rows=1, cols=len(header))
    grid.style = "Table Grid"
    grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid.autofit = False
    for index, text in enumerate(header):
        cell = grid.rows[0].cells[index]
        cell.text = ""
        cell.paragraphs[0].add_run(fr(text)).bold = True
        _shade(cell, HEADER_FILL)
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    grid.rows[0]._tr.get_or_add_trPr().append(repeat)
    for values in rows:
        cells = grid.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = fr(str(value))
    for row in grid.rows:
        for index, width in enumerate(widths_cm):
            row.cells[index].width = Cm(width)
            for paragraph in row.cells[index].paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                for run in paragraph.runs:
                    run.font.size = Pt(font_size)
    return grid


def to_bytes(document) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()
