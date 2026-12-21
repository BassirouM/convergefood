"""Un PDF d'une page, sans dépendance : les documents fictifs de la démonstration.

Police standard du PDF (Helvetica) en encodage WinAnsi : les lettres accentuées du français passent.
"""
from __future__ import annotations

import textwrap

from core.text import windows_1252

PAGE_WIDTH, PAGE_HEIGHT = 595, 842  # A4, en points
MARGIN = 64
CHARACTERS_PER_LINE = 88  # corps 11


def _text(value: str) -> bytes:
    raw = windows_1252(value).encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def one_page(title: str, paragraphs: list[str], footer: str) -> bytes:
    """Un titre en gras, des paragraphes séparés par une ligne vide, une note de bas de page."""
    lines = [b"BT", b"/F2 16 Tf", f"{MARGIN} {PAGE_HEIGHT - 90} Td".encode(), b"(" + _text(title) + b") Tj",
             b"/F1 11 Tf", b"15 TL", b"T*"]
    for paragraph in paragraphs:
        for line in textwrap.wrap(paragraph, CHARACTERS_PER_LINE):
            lines.append(b"T* (" + _text(line) + b") Tj")
        lines.append(b"T*")
    lines += [b"ET", b"BT", b"/F1 8 Tf", f"{MARGIN} 40 Td".encode(), b"(" + _text(footer) + b") Tj", b"ET"]
    content = b"\n".join(lines)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
        "/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream",
        b"<< /Title (" + _text(title) + b") /Producer (ConvergeFood) >>",
    ]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += (f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 7 0 R >>\n"
               f"startxref\n{xref_at}\n%%EOF\n").encode()
    return bytes(output)
