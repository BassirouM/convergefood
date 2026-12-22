"""Validation des visites par le sous-bureau ; le statut est écrit dans Kobo, base de données du PAM."""
from __future__ import annotations

import logging

import requests
from django.utils import translation
from django.utils.translation import gettext, gettext_lazy

from core import dates
from kobo.models import KoboExchange
from kobo.registry import get_form
from kobo.formats import NBSP, KoboError
from kobo.http import explain
from kobo.sources import get_kobo
from plans.constants import APPROVED, ON_HOLD, REFUSED, VALIDATION_STATES

logger = logging.getLogger("convergefood")

# statut → (bouton, message)
VALIDATION_ACTIONS = {
    APPROVED: (gettext_lazy("Valider"), gettext_lazy("Visite validée : le statut est enregistré dans Kobo.")),
    ON_HOLD: (gettext_lazy("Mettre en attente"), gettext_lazy("Visite mise en attente : le statut est enregistré dans Kobo.")),
    REFUSED: (gettext_lazy("Refuser"), gettext_lazy("Visite refusée : le statut est enregistré dans Kobo et elle ne compte plus dans les chiffres.")),
}


def _why(error: Exception, form, kobo_id: int) -> str:
    response = getattr(error, "response", None)
    if response is not None and response.status_code == 404:
        return gettext("Soumission %(id)s introuvable dans Kobo (404)\u00a0: elle a peut-être été supprimée. "
                       "Synchronisez, puis réessayez.") % {"id": kobo_id}
    return explain(error, form, writing=True)


def set_followup_validation(user, followup, status: str) -> None:
    """Écrit le statut dans Kobo d'abord ; la plateforme ne change que si Kobo l'a enregistré."""
    if status not in VALIDATION_ACTIONS:
        raise ValueError(status)
    form = get_form("suivi")
    try:
        record = get_kobo().set_validation_status(form, followup.kobo_id, status, user.username)
    except (KoboError, requests.RequestException, ValueError) as error:
        logger.warning("Validation non enregistrée par Kobo (soumission %s) : %s", followup.kobo_id, error)
        reason = _why(error, form, followup.kobo_id)
        KoboExchange.record(KoboExchange.WRITE, form.key, "Statut de validation", 1, ok=False,
                            detail=f"Soumission {followup.kobo_id}{NBSP}: {reason}", user=user)
        raise KoboError(gettext("Kobo n'a pas enregistré la validation. %(reason)s") % {"reason": reason}) from error
    followup.validation_status = status
    followup.validated_by = user.username
    followup.validated_at = dates.now()
    followup.raw = {**(followup.raw or {}), "_validation_status": record}
    followup.save(update_fields=["validation_status", "validated_by", "validated_at", "raw", "updated_at"])
    with translation.override("fr"):  # le journal des échanges reste en français
        label = f"Statut de validation : {VALIDATION_STATES[status]}"
    KoboExchange.record(KoboExchange.WRITE, form.key, label, 1,
                        detail=f"Soumission {followup.kobo_id} ({followup.commitment.code})", user=user)
