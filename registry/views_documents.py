"""Documents de la coopérative et page « Fiche et documents » d'une coopérative pour les équipes."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST
from django.utils.translation import gettext

from core import permissions as perms
from core.navigation import cooperative_tabs
from registry import documents, services
from registry.forms import DocumentForm
from registry.models import CooperativeDocument, SheetUpdate


def coop_documents(request):
    """Espace coopérative : les documents de sa coopérative (lecture pour les membres)."""
    cooperative = services.own_cooperative(request.user)
    if cooperative is None:
        return redirect("plans:dashboard")
    return render(request, "registry/documents.html", {
        "cooperative": cooperative,
        "rows": documents.rows(cooperative),
        "can_manage": perms.can_manage_documents(request.user, cooperative),
    })


def _add_document(request, cooperative, back_url: str):
    form = DocumentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            document = documents.add(cooperative, form.cleaned_data, request.user)
        except documents.DocumentError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Document « {document.title} » enregistré : "
                                      "les membres de la coopérative peuvent le consulter.")
            return redirect(back_url)
    return render(request, "registry/document_ajouter.html", {
        "form": form, "cooperative": cooperative, "back_url": back_url,
    })


@require_http_methods(["GET", "POST"])
def coop_document_add(request):
    cooperative = services.own_cooperative(request.user)
    if cooperative is None or not perms.can_manage_documents(request.user, cooperative):
        raise PermissionDenied(gettext("Seul l'administrateur de la coopérative dépose ses documents."))
    return _add_document(request, cooperative, reverse("registry:coop_documents"))


def _team_cooperative(user, code: str):
    cooperative = perms.get_visible_cooperative(user, code)
    if not perms.can_view_documents(user, cooperative):
        raise Http404(gettext("Coopérative introuvable."))
    return cooperative


@perms.allowed(perms.can_view_sheets)
def cooperative_page(request, code: str):
    """Équipes (PAM, agent du partenaire) : la fiche confirmée de la coopérative et ses documents."""
    user = request.user
    cooperative = _team_cooperative(user, code)
    pending = services.pending_update(cooperative)
    decision = services.latest_decision(cooperative)
    return render(request, "registry/cooperative.html", {
        "cooperative": cooperative,
        "sheet": services.sheet_of(cooperative),
        "fact_sections": services.fact_sections(cooperative),
        "can_correct": perms.can_correct_profile(user),
        "pending": pending,
        "pending_lines": services.change_lines(pending) if pending else [],
        "returned": decision if decision is not None and decision.status == SheetUpdate.RETURNED and not pending else None,
        "partner_label": services.partner_label(cooperative),
        "rows": documents.rows(cooperative),
        "can_manage": perms.can_manage_documents(user, cooperative),
        "tabs": cooperative_tabs(cooperative, "fiche", user),
        "back_url": reverse("plans:list"),
        "back_label": gettext("Tous les plans"),
    })


@require_http_methods(["GET", "POST"])
@perms.allowed(perms.can_view_sheets)
def cooperative_document_add(request, code: str):
    if perms.role(request.user) != perms.ADMIN:
        raise PermissionDenied(gettext("Seul le super administrateur dépose un document pour une coopérative."))
    cooperative = _team_cooperative(request.user, code)
    return _add_document(request, cooperative, reverse("registry:cooperative", args=[cooperative.code]))


@require_POST
def document_remove(request, pk: int):
    user = request.user
    document = get_object_or_404(CooperativeDocument.objects.select_related("cooperative"), pk=pk)
    if not perms.can_view_documents(user, document.cooperative):
        raise Http404(gettext("Document introuvable."))
    if not perms.can_manage_documents(user, document.cooperative):
        raise PermissionDenied(gettext("Seuls l'administrateur de la coopérative et le super administrateur retirent ses documents."))
    code = document.cooperative.code
    title = documents.remove(document, user)
    messages.success(request, f"Document « {title} » retiré.")
    if perms.is_cooperative(user):
        return redirect("registry:coop_documents")
    return redirect("registry:cooperative", code=code)
