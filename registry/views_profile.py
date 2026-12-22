"""Le profil de la coopérative (fiche, maturité, diagnostic) et les corrections de la coordination."""
from __future__ import annotations

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from django.utils.translation import gettext

from core import dates
from core import permissions as perms
from core.navigation import cooperative_tabs
from plans.models import Cooperative
from registry import maturity, services
from registry.forms import AssessmentForm, CorrectionForm, DiagnosticForm
from registry.models import Diagnostic, MaturityAssessment

MODULE = "registre"


def _diagnostic(cooperative) -> Diagnostic | None:
    return Diagnostic.objects.filter(cooperative=cooperative).first()


def profile_context(user, cooperative) -> dict:
    diagnostic = _diagnostic(cooperative)
    return {"cooperative": cooperative, "profile": maturity.profile(cooperative), "diagnostic": diagnostic,
            "priorities": maturity.priorities_of(diagnostic), "can_correct": perms.can_correct_profile(user)}


@perms.requires_module(MODULE)
def coop_profile(request):
    """La coopérative lit son profil de maturité et son diagnostic."""
    cooperative = services.own_cooperative(request.user)
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    return render(request, "registry/profil.html", profile_context(request.user, cooperative))


def _team_cooperative(user, code: str) -> Cooperative:
    cooperative = get_object_or_404(Cooperative.objects.select_related("partner"), code=code)
    if perms.is_cooperative(user) or not perms.can_view_profile(user, cooperative):
        raise Http404(gettext("Coopérative introuvable."))
    return cooperative


@perms.requires_module(MODULE)
def cooperative_profile(request, code: str):
    cooperative = _team_cooperative(request.user, code)
    context = profile_context(request.user, cooperative) | {
        "tabs": cooperative_tabs(cooperative, "profil", request.user), "back_url": reverse("plans:list"),
        "back_label": gettext("Tous les plans")}
    return render(request, "registry/profil.html", context)


def _profile_url(cooperative) -> str:
    return reverse("registry:profile", args=[cooperative.code])


@require_http_methods(["GET", "POST"])
@perms.requires_module(MODULE)
@perms.allowed(perms.can_correct_profile)
def sheet_correct(request, code: str):
    cooperative = _team_cooperative(request.user, code)
    form = CorrectionForm(request.POST or None, initial=services.form_initial(cooperative))
    if request.method == "POST" and form.is_valid():
        try:
            services.correct(cooperative, form.cleaned_data, request.user, note=form.cleaned_data.get("note", ""))
        except services.UpdateError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, gettext("Fiche corrigée : le changement compte tout de suite et reste dans l'historique."))
            return redirect("registry:cooperative", code=cooperative.code)
    return render(request, "registry/correction.html", {
        "cooperative": cooperative, "form": form, "title": gettext("Corriger la fiche"),
        "lead": gettext("Pour corriger une erreur. Le changement compte tout de suite et reste dans l'historique des mises à jour."),
        "submit": gettext("Enregistrer la correction"), "back_url": reverse("registry:cooperative", args=[cooperative.code]),
        "sections": True})


def _assessment_values(assessment: MaturityAssessment) -> dict:
    return {"assessed_on": assessment.assessed_on, "source": assessment.source, "index": assessment.index,
            **assessment.scores}


@require_http_methods(["GET", "POST"])
@perms.requires_module(MODULE)
@perms.allowed(perms.can_correct_profile)
def maturity_add(request, code: str):
    cooperative = _team_cooperative(request.user, code)
    form = AssessmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            maturity.record(cooperative, form.cleaned_data, request.user)
        except maturity.MaturityError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, gettext("Évaluation enregistrée : elle s'affiche à côté de la situation de référence."))
            return redirect(_profile_url(cooperative))
    return render(request, "registry/maturite.html", {
        "cooperative": cooperative, "form": form, "title": gettext("Ajouter une évaluation"),
        "submit": gettext("Enregistrer l'évaluation"), "back_url": _profile_url(cooperative)})


@require_http_methods(["GET", "POST"])
@perms.requires_module(MODULE)
@perms.allowed(perms.can_correct_profile)
def maturity_correct(request, code: str, pk: int):
    cooperative = _team_cooperative(request.user, code)
    assessment = get_object_or_404(MaturityAssessment, pk=pk, cooperative=cooperative)
    form = AssessmentForm(request.POST or None, initial=_assessment_values(assessment))
    if request.method == "POST" and form.is_valid():
        try:
            maturity.correct(assessment, form.cleaned_data, request.user)
        except maturity.MaturityError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, gettext("Évaluation corrigée."))
            return redirect(_profile_url(cooperative))
    title = (gettext("Corriger la situation de référence") if assessment.is_reference
             else gettext("Corriger l'évaluation"))
    return render(request, "registry/maturite.html", {
        "cooperative": cooperative, "form": form, "title": title, "submit": gettext("Enregistrer la correction"),
        "back_url": _profile_url(cooperative), "assessment": assessment})


def _diagnostic_values(diagnostic: Diagnostic) -> dict:
    values = {"constraints": "\n".join(diagnostic.constraints), "findings": "\n".join(diagnostic.findings),
              "training_needs": diagnostic.training_needs}
    for row, item in enumerate(diagnostic.priorities[:3], start=1):
        for part in ("domain", "support", "modality", "indicator"):
            values[f"p{row}_{part}"] = item.get(part, "")
    return values


@require_http_methods(["GET", "POST"])
@perms.requires_module(MODULE)
@perms.allowed(perms.can_correct_profile)
def diagnostic_correct(request, code: str):
    cooperative = _team_cooperative(request.user, code)
    diagnostic = _diagnostic(cooperative) or Diagnostic(cooperative=cooperative, source="Saisi par la coordination")
    known = [item.get("domain", "") for item in diagnostic.priorities]
    form = DiagnosticForm(request.POST or None, initial=_diagnostic_values(diagnostic), known_domains=known)
    if request.method == "POST" and form.is_valid():
        diagnostic.constraints = form.lines(form.cleaned_data["constraints"])
        diagnostic.findings = form.lines(form.cleaned_data["findings"])
        diagnostic.priorities = form.priorities()
        diagnostic.training_needs = " ".join(form.cleaned_data["training_needs"].split())
        diagnostic.updated_by, diagnostic.updated_at = request.user, dates.now()
        diagnostic.save()
        messages.success(request, gettext("Diagnostic corrigé."))
        return redirect(_profile_url(cooperative))
    return render(request, "registry/diagnostic.html", {
        "cooperative": cooperative, "form": form, "back_url": _profile_url(cooperative)})
