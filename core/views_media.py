"""Fichiers téléversés (photos de preuve, documents des coopératives) servis après contrôle des droits.

Le dossier des médias n'est jamais ouvert directement : chaque dossier a sa règle d'accès, donnée par le module qui
le garde (champ `media` de son `ModuleSpec`). Un fichier hors périmètre, inconnu, d'un dossier sans règle ou d'un
module coupé renvoie 404, comme un objet hors périmètre.

Les sons et les vidéos sont servis par morceaux (en-tête `Range`) : un téléphone commence la lecture sans tout
télécharger, et Safari sur iPhone ne lit rien sans cela.
"""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path, PurePosixPath

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.utils._os import safe_join
from django.utils.translation import gettext

from core import modules
from core.media_files import CONTENT_TYPES

STREAMED_TYPES = set(CONTENT_TYPES.values())
INLINE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf"} | STREAMED_TYPES
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")
CHUNK = 64 * 1024


def _content_type(path: Path) -> str:
    return CONTENT_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def byte_range(header: str, size: int) -> tuple[int, int] | None | bool:
    """Le morceau demandé par l'en-tête `Range` : (premier, dernier octet). None : le fichier entier (pas d'en-tête,
    ou plusieurs morceaux demandés). False : le morceau est hors du fichier."""
    match = RANGE.match((header or "").strip())
    if match is None:
        return None
    first, last = match.groups()
    if not first and not last:
        return None
    if not first:
        wanted = int(last)
        return (max(0, size - wanted), size - 1) if wanted and size else False
    start = int(first)
    end = min(int(last), size - 1) if last else size - 1
    if start >= size or end < start:
        return False
    return start, end


def _read(path: Path, start: int, length: int):
    with path.open("rb") as handle:
        handle.seek(start)
        while length > 0:
            data = handle.read(min(CHUNK, length))
            if not data:
                break
            length -= len(data)
            yield data


def _ranged(request, path: Path, content_type: str):
    """La réponse 206 ou 416 d'une demande de morceau ; None pour envoyer le fichier entier."""
    size = path.stat().st_size
    wanted = byte_range(request.headers.get("Range", ""), size)
    if wanted is None:
        return None
    if wanted is False:
        response = HttpResponse(status=416)
        response["Content-Range"] = f"bytes */{size}"
        return response
    start, end = wanted
    response = StreamingHttpResponse(_read(path, start, end - start + 1), status=206, content_type=content_type)
    response["Content-Range"] = f"bytes {start}-{end}/{size}"
    response["Content-Length"] = str(end - start + 1)
    return response


def media(request, path: str):
    name = PurePosixPath(path)
    if name.is_absolute() or ".." in name.parts or len(name.parts) < 2:
        raise Http404(gettext("Fichier introuvable."))
    guard = modules.media_rule(name.parts[0])
    if guard is None or not guard(request.user, str(name)):
        raise Http404(gettext("Fichier introuvable."))
    try:
        full_path = Path(safe_join(settings.MEDIA_ROOT, str(name)))
    except SuspiciousFileOperation as error:
        raise Http404(gettext("Fichier introuvable.")) from error
    if not full_path.is_file():
        raise Http404(gettext("Fichier introuvable."))
    content_type = _content_type(full_path)
    streamed = content_type in STREAMED_TYPES
    response = _ranged(request, full_path, content_type) if streamed else None
    if response is None:
        inline = content_type in INLINE_TYPES
        response = FileResponse(full_path.open("rb"), as_attachment=not inline,
                                content_type=content_type if inline else "application/octet-stream")
    if streamed:
        response["Accept-Ranges"] = "bytes"
    response["Cache-Control"] = "private, max-age=3600"
    response["X-Content-Type-Options"] = "nosniff"
    return response
