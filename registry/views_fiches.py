"""Import des fiches du diagnostic (document Word) : téléverser, voir l'aperçu, confirmer."""
from __future__ import annotations

import re
import secrets
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core.permissions import allowed, can_import
from registry import fiches

PENDING_DIR = Path(settings.INSTANCE_DIR) / "imports"
TOKEN = re.compile(r"[0-9a-f]{32}")
MAX_BYTES = 10 * 1024 * 1024  # le document des 44 fiches pèse environ 170 Ko


def _pending_path(token: str) -> Path | None:
    if not TOKEN.fullmatch(token or ""):
        return None
    return PENDING_DIR / f"fiches-{token}.docx"


def _counted(count: int, one: str, many: str) -> str:
    return f"{count} {one if count <= 1 else many}"


def _page(request, **context):
    return render(request, "registry/import_fiches.html", context)


@allowed(can_import)
def import_page(request):
    if request.method != "POST":
        return _page(request)
    upload = request.FILES.get("fichier")
    if upload is None:
        return _page(request, upload_error="Choisissez le document Word des fiches (.docx).")
    if not upload.name.lower().endswith(".docx"):
        return _page(request, upload_error="Le fichier doit être un document Word (.docx).")
    if upload.size > MAX_BYTES:
        return _page(request, upload_error="Fichier trop lourd : 10 Mo au plus.")
    content = upload.read()
    try:
        reading = fiches.read(BytesIO(content))
    except fiches.FicheError as error:
        return _page(request, upload_error=str(error))
    token = ""
    if reading.ok:
        PENDING_DIR.mkdir(parents=True, exist_ok=True)
        token = secrets.token_hex(16)
        _pending_path(token).write_bytes(content)
    return _page(request, reading=reading, rows=fiches.matches(reading) if reading.ok else [], token=token,
                 filename=upload.name, read_label=_counted(reading.found, "fiche lue", "fiches lues"))


@require_POST
@allowed(can_import)
def import_confirm(request):
    path = _pending_path(request.POST.get("token", ""))
    if path is None or not path.exists():
        messages.error(request, gettext("Aperçu expiré : téléversez de nouveau le document."))
        return redirect("registry:fiches_import")
    try:
        summary = fiches.apply(fiches.read(BytesIO(path.read_bytes())), by=request.user)
    except fiches.FicheError as error:
        messages.error(request, str(error))
        return redirect("registry:fiches_import")
    finally:
        path.unlink(missing_ok=True)
    total = summary.created + summary.updated
    messages.success(request, f"{_counted(total, 'fiche importée', 'fiches importées')}\u00a0: "
                              f"{_counted(summary.created, 'coopérative créée', 'coopératives créées')}, "
                              f"{_counted(summary.updated, 'mise à jour', 'mises à jour')}.")
    return redirect("registry:fiches_import")
