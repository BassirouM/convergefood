"""Espace « Ma coopérative » (fiche, modules) et circuit des mises à jour de la fiche."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from django.utils.translation import gettext

from core import modules, permissions as perms
from core.overview import coop_module_lines
from registry import documents, services
from registry.forms import SheetForm
from registry.models import SheetUpdate


def coop_home(request):
    """Accueil d'un compte de coopérative : sa fiche et ce que chaque module dit d'elle."""
    cooperative = services.own_cooperative(request.user)
    if cooperative is None:
        return redirect("plans:dashboard")
    pending = services.pending_update(cooperative)
    decision = services.latest_decision(cooperative)
    returned = decision if decision is not None and decision.status == SheetUpdate.RETURNED and not pending else None
    return render(request, "registry/ma_cooperative.html", {
        "cooperative": cooperative,
        "todo": modules.todo_items(request.user),
        "actions": modules.coop_actions(request.user, cooperative),
        "sheet": services.sheet_of(cooperative),
        "fact_sections": services.fact_sections(cooperative),
        "pending": pending,
        "pending_lines": services.change_lines(pending) if pending else [],
        "returned": returned,
        "can_edit": perms.can_edit_sheet(request.user, cooperative),
        "partner_label": services.partner_label(cooperative),
        "module_lines": coop_module_lines(cooperative),
        "documents": documents.rows(cooperative, limit=3),
        "documents_count": cooperative.documents.count(),
        "can_manage_documents": perms.can_manage_documents(request.user, cooperative),
    })


@require_http_methods(["GET", "POST"])
def sheet_edit(request):
    cooperative = services.own_cooperative(request.user)
    if cooperative is None or not perms.can_edit_sheet(request.user, cooperative):
        raise PermissionDenied(gettext("Seul l'administrateur de la coopérative met sa fiche à jour."))
    if services.pending_update(cooperative) is not None:
        messages.warning(request, gettext("Une mise à jour attend déjà la confirmation de la coordination."))
        return redirect("registry:coop_home")
    form = SheetForm(request.POST or None, initial=services.form_initial(cooperative))
    if request.method == "POST" and form.is_valid():
        try:
            services.propose(cooperative, form.cleaned_data, request.user, note=form.cleaned_data.get("note", ""))
        except services.UpdateError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, gettext("Mise à jour envoyée à la coordination. Elle compte dès sa confirmation."))
            return redirect("registry:coop_home")
    return render(request, "registry/fiche_modifier.html", {
        "form": form, "cooperative": cooperative, "partner_label": services.partner_label(cooperative),
    })


@perms.allowed(perms.can_view_updates)
def updates(request):
    user = request.user
    scoped = services.scoped_updates(user)
    pending = [{"update": update, "lines": services.change_lines(update),
                "can_decide": perms.can_confirm_update(user, update.cooperative),
                "partner_label": services.partner_label(update.cooperative)}
               for update in scoped.filter(status=SheetUpdate.PENDING)]
    history = [{"update": update, "lines": services.change_lines(update)}
               for update in scoped.exclude(status=SheetUpdate.PENDING).order_by("-decided_at", "-id")[:50]]
    return render(request, "registry/mises_a_jour.html", {
        "pending": pending, "history": history,
    })


def _update_in_scope(user, pk: int) -> SheetUpdate:
    update = services.scoped_updates(user).filter(pk=pk).first()
    if update is None:
        raise Http404(gettext("Mise à jour introuvable."))
    return update


@require_POST
@perms.allowed(perms.can_confirm_update)
def confirm(request, pk: int):
    update = _update_in_scope(request.user, pk)
    try:
        messages.success(request, services.confirm(update, request.user))
    except services.UpdateError as error:
        messages.error(request, str(error))
    return redirect("registry:updates")


@require_POST
@perms.allowed(perms.can_confirm_update)
def send_back(request, pk: int):
    update = _update_in_scope(request.user, pk)
    try:
        messages.success(request, services.send_back(update, request.user, request.POST.get("remarque", "")))
    except services.UpdateError as error:
        messages.error(request, str(error))
    return redirect("registry:updates")
