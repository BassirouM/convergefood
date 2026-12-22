"""Import des plans : téléverser, contrôler, voir l'aperçu, confirmer. Modèle à télécharger."""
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

from core.exports import workbook_response
from core.permissions import allowed, can_import
from plans.importer import apply_plan_workbook, check_plan_workbook, template_workbook
from plans.models import ImportRun

PENDING_DIR = Path(settings.INSTANCE_DIR) / "imports"
TOKEN = re.compile(r"[0-9a-f]{32}")


def _pending_path(token: str) -> Path | None:
    if not TOKEN.fullmatch(token or ""):
        return None
    return PENDING_DIR / f"{token}.xlsx"


def _page(request, **context):
    context.setdefault("history", ImportRun.objects.select_related("user")[:5])
    return render(request, "plans/import.html", context)


@allowed(can_import)
def import_page(request):
    if request.method != "POST":
        return _page(request)
    upload = request.FILES.get("fichier")
    if upload is None:
        return _page(request, upload_error=gettext("Choisissez un fichier Excel (.xlsx)."))
    if not upload.name.lower().endswith(".xlsx"):
        return _page(request, upload_error=gettext("Le fichier doit être un classeur Excel (.xlsx)."))
    if upload.size > settings.MAX_SHEET_UPLOAD_BYTES:
        return _page(request, upload_error=gettext("Fichier trop lourd : 2 Mo au plus."))
    content = upload.read()
    result = check_plan_workbook(BytesIO(content))
    token = ""
    if result.ok:
        PENDING_DIR.mkdir(parents=True, exist_ok=True)
        token = secrets.token_hex(16)
        _pending_path(token).write_bytes(content)
        request.session["import_filename"] = upload.name[:200]
    return _page(request, result=result, token=token, filename=upload.name)


@require_POST
@allowed(can_import)
def import_confirm(request):
    path = _pending_path(request.POST.get("token", ""))
    if path is None or not path.exists():
        messages.error(request, gettext("Aperçu expiré : téléversez de nouveau le fichier."))
        return redirect("plans:import")
    try:
        with path.open("rb") as handle:
            result = apply_plan_workbook(handle, user=request.user, filename=request.session.get("import_filename", ""))
    finally:
        path.unlink(missing_ok=True)
    if not result.ok:
        return _page(request, result=result, token="")
    messages.success(
        request,
        gettext("Import terminé : %(new_coops)s coopérative(s) et %(new_commitments)s engagement(s) nouveaux, %(changed_coops)s coopérative(s) et %(changed_commitments)s engagement(s) modifiés.") % {
            "new_coops": result.created["cooperatives"], "new_commitments": result.created["commitments"],
            "changed_coops": result.updated["cooperatives"], "changed_commitments": result.updated["commitments"]},
    )
    return redirect("plans:import")


@allowed(can_import)
def import_template(request):
    return workbook_response(template_workbook(), "modele_plans_engagement.xlsx")
