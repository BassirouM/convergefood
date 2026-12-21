"""Fichiers des ressources : les formats des documents des coopératives, plus PowerPoint ; 20 Mo au plus.

Comme pour les documents des coopératives, le contenu du fichier doit correspondre à son type (un .pdf commence par
« %PDF- », un .pptx est une archive PowerPoint…).
"""
from __future__ import annotations

from registry.documents import KINDS as DOCUMENT_KINDS
from registry.documents import DocumentError, FileKind, _content_matches, _extension, size_label

KINDS = {**DOCUMENT_KINDS, "pptx": FileKind("PowerPoint", b"PK\x03\x04", office_part="ppt/presentation.xml")}
ACCEPT = ",".join(f".{extension}" for extension in KINDS)  # attribut « accept » du champ fichier
MAX_SIZE = 20 * 1024 * 1024  # 20 Mo : un rapport illustré ; au-delà, un lien vers le document
UNKNOWN = FileKind("Fichier", b"")

__all__ = ["ACCEPT", "DocumentError", "KINDS", "MAX_SIZE", "check_upload", "kind_label", "size_label"]


def check_upload(upload) -> None:
    kind = KINDS.get(_extension(upload.name))
    if kind is None:
        raise DocumentError("Formats acceptés\u00a0: PDF, Word (.docx), Excel (.xlsx), PowerPoint (.pptx), JPG et PNG.")
    if upload.size > MAX_SIZE:
        raise DocumentError("Le fichier dépasse 20\u00a0Mo\u00a0: enregistrez-le en PDF plus léger, ou donnez le lien "
                            "vers le document en ligne.")
    if not _content_matches(upload, kind):
        raise DocumentError(f"Le contenu du fichier ne correspond pas à un fichier {kind.label}\u00a0: ouvrez-le pour "
                            "le vérifier, puis déposez-le de nouveau.")


def kind_label(extension: str) -> str:
    return KINDS.get(extension, UNKNOWN).label
