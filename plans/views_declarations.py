"""Déclarations d'avancement : la coopérative déclare, le PAM vérifie, Kobo reçoit."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core import permissions as perms
from kobo.formats import NBSP
from plans import declarations
from plans.forms_declarations import DeclarationForm
from plans.models import Commitment, ProgressDeclaration

HISTORY_SIZE = 30
BACK_TO_LIST = "liste"


def _visible_commitment(user, code: str) -> Commitment:
    commitment = (Commitment.objects.select_related("plan__cooperative__partner")
                  .filter(code=str(code).upper()).first())
    if commitment is None or not perms.can_view_cooperative(user, commitment.plan.cooperative):
        raise Http404(gettext("Engagement introuvable."))
    return commitment


def declare(request, code: str):
    """« Déclarer l'avancement » : l'administrateur de la coopérative dit où en est un engagement de son plan."""
    commitment = _visible_commitment(request.user, code)
    cooperative = commitment.plan.cooperative
    if not perms.can_declare_progress(request.user, cooperative):
        raise PermissionDenied
    page = reverse("plans:commitment", args=[commitment.code])
    reason = declarations.blocked_reason(commitment)
    if reason:
        messages.error(request, reason)
        return redirect(page)
    form = DeclarationForm(request.POST or None, request.FILES or None, commitment=commitment)
    if request.method == "POST" and form.is_valid():
        try:
            declarations.declare(commitment, by=request.user, **form.values())
        except declarations.DeclarationError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Déclaration envoyée{NBSP}: la coordination la vérifie avant qu'elle parte dans Kobo.")
            return redirect(page)
    return render(request, "plans/declarer.html", {
        "form": form, "commitment": commitment, "cooperative": cooperative, "back_url": page,
        "partner_label": declarations.partner_label(cooperative),
    })


def _row(user, declaration: ProgressDeclaration) -> dict:
    commitment = declaration.commitment
    cooperative = commitment.plan.cooperative
    waiting = declaration.status == ProgressDeclaration.PENDING
    return {
        "declaration": declaration,
        "commitment": commitment,
        "cooperative": cooperative,
        "state": declarations.state_label(declaration),
        "value": declarations.value_text(declaration),
        "declared_by": declarations.author_label(declaration.declared_by),
        "decided_by": declarations.author_label(declaration.decided_by) if declaration.decided_by_id else "",
        "can_verify": waiting and perms.can_verify_declaration(user, cooperative),
        "partner_label": declarations.partner_label(cooperative),
    }


@perms.allowed(perms.can_view_declarations)
def declaration_list(request):
    """« Déclarations des coopératives » : le PAM les vérifie ; l'agent suit celles de son partenaire."""
    rows = declarations.scoped(request.user)
    pending = [_row(request.user, item) for item in rows.filter(status=ProgressDeclaration.PENDING).order_by("declared_at")]
    history = [_row(request.user, item) for item in
               rows.exclude(status=ProgressDeclaration.PENDING).order_by("-decided_at", "-pk")[:HISTORY_SIZE]]
    return render(request, "plans/declarations.html", {
        "pending": pending, "history": history,
        "back_to_list": BACK_TO_LIST,
    })


def _answer(request, pk: int, action) -> None:
    declaration = declarations.scoped(request.user).filter(pk=pk).first()
    if declaration is None:
        raise Http404(gettext("Déclaration introuvable."))
    if not perms.can_verify_declaration(request.user, declaration.commitment.plan.cooperative):
        raise PermissionDenied
    try:
        messages.success(request, action(declaration))
    except declarations.DeclarationError as error:
        messages.error(request, str(error))
    if request.POST.get("retour") == BACK_TO_LIST:
        return redirect("plans:declarations")
    return redirect("plans:commitment", declaration.commitment.code)


@require_POST
def confirm(request, pk: int):
    return _answer(request, pk, lambda declaration: declarations.confirm(declaration, request.user))


@require_POST
def send_back(request, pk: int):
    remark = request.POST.get("remark", "")
    return _answer(request, pk, lambda declaration: declarations.send_back(declaration, request.user, remark))
