"""Documents de la coopérative : formats acceptés, contrôle du contenu, dépôt et retrait.

Un fichier est accepté si son extension est connue, s'il pèse 10 Mo au plus et si ses premiers octets
correspondent bien à son type (un .pdf commence par « %PDF- », un .docx est une archive Word…).
"""
from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from django.utils.translation import gettext

from core import permissions as perms
from registry.models import CooperativeDocument

MAX_SIZE = 10 * 1024 * 1024  # 10 Mo : un PDF numérisé de plusieurs pages
FOLDER = "documents"


@dataclass(frozen=True)
class FileKind:
    label: str
    signature: bytes
    office_part: str = ""  # fichier obligatoire dans une archive Word ou Excel
    inline: bool = False  # ouvert dans le navigateur plutôt que téléchargé


KINDS = {
    "pdf": FileKind("PDF", b"%PDF-", inline=True),
    "jpg": FileKind("JPG", b"\xff\xd8\xff", inline=True),
    "jpeg": FileKind("JPG", b"\xff\xd8\xff", inline=True),
    "png": FileKind("PNG", b"\x89PNG\r\n\x1a\n", inline=True),
    "docx": FileKind("Word", b"PK\x03\x04", office_part="word/document.xml"),
    "xlsx": FileKind("Excel", b"PK\x03\x04", office_part="xl/workbook.xml"),
}
ACCEPT = ",".join(f".{extension}" for extension in KINDS)  # attribut « accept » du champ fichier


class DocumentError(ValueError):
    """Dépôt refusé : le message dit quoi corriger."""


def _extension(name: str) -> str:
    return PurePosixPath(name or "").suffix.lower().lstrip(".")


def _content_matches(upload, kind: FileKind) -> bool:
    upload.seek(0)
    head = upload.read(len(kind.signature))
    upload.seek(0)
    if head != kind.signature:
        return False
    if not kind.office_part:
        return True
    try:
        with zipfile.ZipFile(upload) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        return False
    finally:
        upload.seek(0)
    return "[Content_Types].xml" in names and kind.office_part in names


def check_upload(upload) -> None:
    kind = KINDS.get(_extension(upload.name))
    if kind is None:
        raise DocumentError(gettext("Formats acceptés : PDF, JPG, PNG, Word (.docx) et Excel (.xlsx)."))
    if upload.size > MAX_SIZE:
        raise DocumentError(gettext("Le fichier dépasse 10 Mo : numérisez-le en noir et blanc ou déposez-le en plusieurs parties."))
    if not _content_matches(upload, kind):
        raise DocumentError(gettext("Le contenu du fichier ne correspond pas à un fichier %(kind)s : ouvrez-le pour le vérifier, puis déposez-le de nouveau.") % {
            "kind": kind.label})


def size_label(size: int) -> str:
    """« 12\u00a0Ko », « 2,4\u00a0Mo »."""
    from core.templatetags.fr import english

    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))}\u00a0{'KB' if english() else 'Ko'}"
    if english():
        return f"{size / (1024 * 1024):.1f}\u00a0MB"
    return f"{size / (1024 * 1024):.1f}".replace(".", ",") + "\u00a0Mo"


@dataclass(frozen=True)
class DocumentRow:
    document: CooperativeDocument
    kind: str
    size: str


def rows(cooperative, limit: int | None = None) -> list[DocumentRow]:
    documents = cooperative.documents.all()
    if limit is not None:
        documents = documents[:limit]
    return [DocumentRow(document, KINDS.get(document.extension, FileKind("Fichier", b"")).label,
                        size_label(document.size)) for document in documents]


def add(cooperative, data: dict, by) -> CooperativeDocument:
    if not perms.can_manage_documents(by, cooperative):
        raise DocumentError(gettext("Seuls l'administrateur de la coopérative et le super administrateur déposent ses documents."))
    upload = data["file"]
    check_upload(upload)
    document = CooperativeDocument(cooperative=cooperative, title=data["title"].strip(), category=data["category"],
                                   document_date=data["document_date"], size=upload.size, uploaded_by=by)
    document.file.save(upload.name, upload, save=False)
    document.save()
    return document


def remove(document: CooperativeDocument, by) -> str:
    if not perms.can_manage_documents(by, document.cooperative):
        raise DocumentError(gettext("Seuls l'administrateur de la coopérative et le super administrateur retirent ses documents."))
    title, storage, name = document.title, document.file.storage, document.file.name
    document.delete()
    if name:
        storage.delete(name)
    return title
