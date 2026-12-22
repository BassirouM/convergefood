"""Pages Kobo (synchronisation, formulaire simulé, validation) et réception en direct.

L'API Kobo simulée de la démonstration est dans `kobo/mock_api.py`.
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.crypto import constant_time_compare
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core import permissions as perms
from core.accounts import display_name
from core.modules import counted
from core.permissions import allowed
from kobo import provisioning
from kobo.check import run_check
from kobo.forms import SimulationForm
from kobo.http import normalize
from kobo.models import KoboExchange, MockSubmission, SyncRun
from kobo.parsing import SubmissionError, json_body, text
from kobo.registry import enabled_forms, get_form
from kobo.simulation import create_mock_submission
from kobo.formats import KoboError
from kobo.sync import CREATED, RESULT_LABELS, apply_one, sync_all, sync_summary
from kobo.trial import RECEIVED, is_trial, reception_detail
from kobo.validation import VALIDATION_ACTIONS, set_followup_validation
from plans.constants import ON_HOLD, STATES, VALIDATION_STATES
from plans.models import FollowUp

logger = logging.getLogger("convergefood")
TO_VALIDATE = ("", ON_HOLD)
CHECK_SESSION_KEY = "kobo_check"


def simulation_enabled() -> bool:
    return settings.KOBO_MODE != "live"


def simulated_form_open() -> bool:
    """Le formulaire simulé sert aux essais et aux formations, sur le site de test ; jamais sur le site de production."""
    return simulation_enabled() and settings.DEMO_MODE


# --- Synchronisation --------------------------------------------------------------------------------


def _who(user) -> str:
    return display_name(user) if user else "Automatique"


def _history(limit: int = 10) -> list[dict]:
    groups: dict[str, list[SyncRun]] = {}
    for run in SyncRun.objects.select_related("triggered_by")[: limit * 6]:
        groups.setdefault(run.batch or f"run-{run.pk}", []).append(run)
    rows = []
    for runs in list(groups.values())[:limit]:
        rows.append({
            "at": min(run.started_at for run in runs),
            "who": _who(runs[0].triggered_by),
            "mode": runs[0].mode,
            "forms": len(runs),
            "received": sum(run.received for run in runs),
            "created": sum(run.created for run in runs),
            "updated": sum(run.updated for run in runs),
            "errors": sum(run.error_count for run in runs),
            "failed": any(run.failed for run in runs),
        })
    return rows


def _forms_status() -> list[dict]:
    rows = []
    for spec in enabled_forms():
        last = SyncRun.objects.filter(form=spec.key).first()
        in_kobo = MockSubmission.objects.filter(asset_uid=spec.mock_uid).count() if simulation_enabled() else None
        rows.append({
            "spec": spec,
            "uid": spec.asset_uid or gettext("à régler"),
            "in_kobo": in_kobo if in_kobo is not None else (last.received if last else None),
            "last": last,
            "summary": sync_summary(last) if last else "",
        })
    return rows


@allowed(perms.can_sync)
def sync_page(request):
    if request.method == "POST":
        runs = sync_all(triggered_by=request.user)
        if any(run.failed for run in runs):
            messages.error(request, gettext("Kobo n'a pas répondu pour au moins un formulaire : le détail est ci-dessous. Réessayez plus tard."))
        elif any(run.errors for run in runs):
            messages.warning(request, gettext("Synchronisation terminée avec des soumissions à corriger dans Kobo : voir la liste ci-dessous."))
        else:
            messages.success(request, gettext("Synchronisation terminée."))
        clean = not any(run.failed or run.errors for run in runs)
        target = request.POST.get("next", "")
        if clean and target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
            return redirect(target)  # depuis le tableau de bord : on y revient, chiffres à jour
        return redirect("kobo:sync")
    forms_status = _forms_status()
    last_errors = [error for row in forms_status if row["last"] for error in row["last"].errors]
    counts = dict(FollowUp.objects.values_list("validation_status").annotate(total=Count("id")))
    return render(request, "kobo/synchronisation.html", {
        "forms_status": forms_status,
        "last_errors": last_errors,
        "history": _history(),
        "exchanges": KoboExchange.objects.select_related("user")[:15],
        "to_validate": sum(counts.get(status, 0) for status in TO_VALIDATE),
        "validation_counts": [(VALIDATION_STATES[status], counts.get(status, 0)) for status in VALIDATION_STATES],
        "can_validate": perms.can_validate(request.user),
        "mode_label": _mode_label(),
        "check_steps": request.session.pop(CHECK_SESSION_KEY, None),
        "forms_to_update": provisioning.forms_to_update(),
    })


def _mode_label() -> str:
    if settings.KOBO_MODE != "live":
        return gettext("Kobo simulé")
    return gettext("MoDa (API Ona)") if settings.KOBO_API == "ona" else gettext("Kobo (API KoboToolbox)")


@require_POST
@allowed(perms.can_sync)
def check_connection(request):
    """« Tester la connexion » : ne lit que la description des formulaires, ne modifie rien."""
    steps = run_check(request.user)
    request.session[CHECK_SESSION_KEY] = [{"label": step.label, "ok": step.ok, "detail": step.detail} for step in steps]
    return redirect("kobo:sync")


@require_POST
@allowed(perms.can_sync)
def update_forms(request):
    """« Mettre à jour les formulaires dans Kobo » : y redépose ceux dont une liste a changé, puis les redéploie."""
    try:
        done = provisioning.update_forms(request.user)
    except KoboError as error:
        messages.error(request, gettext("Formulaires non mis à jour dans Kobo. %(error)s") % {"error": error})
        return redirect("kobo:sync")
    if not done:
        messages.info(request, gettext("Les formulaires de Kobo sont déjà à jour."))
        return redirect("kobo:sync")
    messages.success(request, gettext("%(forms)s dans Kobo. Dans KoboCollect, les agents téléchargent la nouvelle version pour voir les nouvelles listes.") % {
        "forms": counted(len(done), gettext("1 formulaire mis à jour"), gettext("formulaires mis à jour"))})
    moved = [f"{item.form.live_setting}={item.uid}" for item in done if item.uid != item.form.live_uid]
    if moved:  # le formulaire réglé était celui d'un autre site : ce site vient de créer le sien
        messages.warning(request, gettext("Kobo a donné un nouvel identifiant : écrivez-le dans le fichier .env du site, puis rechargez le site. %(settings)s") % {
            "settings": " ; ".join(moved)})
    return redirect("kobo:sync")


# --- Formulaire Kobo simulé -----------------------------------------------------------------------------


@allowed(perms.can_simulate)
def simulation(request):
    if not simulated_form_open():
        raise Http404(gettext("Formulaire simulé désactivé : sur le terrain, la saisie se fait dans KoboCollect."))
    form = SimulationForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            submission = create_mock_submission(request.user, form.cleaned_data, photo=form.cleaned_data.get("photo"))
        except KoboError as error:
            messages.error(request, str(error))
        else:
            KoboExchange.record(KoboExchange.WRITE, "suivi", "Nouvelle soumission (formulaire simulé)", 1,
                                detail=f"Soumission {submission.kobo_id}", user=request.user)
            return redirect("kobo:simulation_done", kobo_id=submission.kobo_id)
    return render(request, "kobo/simulation.html", {"form": form, **form.options()})


@allowed(perms.can_simulate)
def simulation_done(request, kobo_id: int):
    if not simulated_form_open():
        raise Http404(gettext("Formulaire simulé désactivé : sur le terrain, la saisie se fait dans KoboCollect."))
    submission = get_object_or_404(MockSubmission, kobo_id=kobo_id, asset_uid=get_form("suivi").mock_uid)
    from plans.models import Commitment

    payload = submission.payload
    commitment = Commitment.objects.filter(code=text(payload, "engagement")).select_related("plan__cooperative").first()
    in_scope = commitment is not None and perms.managed_cooperatives(request.user).filter(pk=commitment.plan.cooperative_id).exists()
    if not in_scope:
        raise Http404(gettext("Soumission hors de votre périmètre."))
    return render(request, "kobo/simulation_envoyee.html", {
        "payload": payload,
        "kobo_id": kobo_id,
        "commitment": commitment,
        "state_label": STATES.get(text(payload, "etat"), ""),
        "can_sync": perms.can_sync(request.user),
    })


# --- Validation des visites -------------------------------------------------------------------------------


@allowed(perms.can_validate)
def validation_list(request):
    pending = (
        FollowUp.objects.filter(validation_status__in=TO_VALIDATE)
        .select_related("commitment__plan__cooperative")
        .order_by("-visit_date", "-kobo_id")
    )
    return render(request, "kobo/validation.html", {
        "rows": pending[:100],
        "total": pending.count(),
        "actions": [(status, label) for status, (label, _message) in VALIDATION_ACTIONS.items()],
    })


@require_POST
@allowed(perms.can_validate)
def validate_followup(request, kobo_id: int):
    followup = get_object_or_404(FollowUp.objects.select_related("commitment"), kobo_id=kobo_id)
    status = request.POST.get("statut", "")
    if status not in VALIDATION_ACTIONS:
        messages.error(request, gettext("Statut inconnu : choisissez Valider, Mettre en attente ou Refuser."))
    else:
        try:
            set_followup_validation(request.user, followup, status)
        except KoboError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, VALIDATION_ACTIONS[status][1])
    target = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        target = ""
    return redirect(target or "kobo:validation")


# --- Réception en direct (service REST de Kobo) ----------------------------------------------------------


def _submission_number(payload) -> int | None:
    value = (payload or {}).get("_id")
    if isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


@csrf_exempt
@login_not_required
@require_POST
def webhook(request, form_key: str):
    """Kobo envoie chaque nouvelle soumission ici dès qu'elle arrive ; même traitement que la synchronisation."""
    token = settings.KOBO_WEBHOOK_TOKEN
    if not token:
        return JsonResponse({"erreur": "Réception désactivée : réglez KOBO_WEBHOOK_TOKEN."}, status=503)
    if not constant_time_compare(request.headers.get("Authorization", ""), f"Token {token}"):
        return JsonResponse({"erreur": "Jeton absent ou incorrect."}, status=401)
    try:
        spec = get_form(form_key)
    except KeyError:
        spec = None
    if spec is None or not spec.enabled:
        return JsonResponse({"erreur": "Formulaire inconnu ou module désactivé."}, status=404)
    payload = json_body(request)
    kobo_id = _submission_number(payload)
    if payload is not None:
        payload = normalize(payload)  # une soumission d'Ona (MoDa) est ramenée au format de la plateforme
    if payload is None or kobo_id is None:
        return JsonResponse({"erreur": "Corps illisible : soumission Kobo au format JSON avec un _id numérique attendue."}, status=400)
    if is_trial(payload):  # l'essai de liaison prouve la réception ; rien n'est gardé
        KoboExchange.record(KoboExchange.RECEIVE, spec.key, RECEIVED, 1, detail=reception_detail(kobo_id))
        return JsonResponse({"resultat": "essai"}, status=200)
    if simulation_enabled():  # en démonstration, le Kobo simulé garde aussi la soumission, comme le vrai Kobo
        MockSubmission.objects.update_or_create(kobo_id=kobo_id, defaults={"asset_uid": spec.mock_uid, "payload": payload})
    try:
        result = apply_one(spec, payload)
    except (SubmissionError, ValueError) as error:
        KoboExchange.record(KoboExchange.RECEIVE, spec.key, "Soumission reçue", 1, ok=False,
                            detail=f"Soumission {payload.get('_id')} : {error}")
        return JsonResponse({"erreur": f"Soumission {payload.get('_id')} : {error}"}, status=400)
    KoboExchange.record(KoboExchange.RECEIVE, spec.key, "Soumission reçue", 1,
                        detail=f"Soumission {payload.get('_id')} : {RESULT_LABELS[result]}")
    return JsonResponse({"resultat": result}, status=201 if result == CREATED else 200)

