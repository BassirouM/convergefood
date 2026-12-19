"""Ce que la plateforme et Kobo ont en commun : statuts de validation, erreurs, résultat d'un test de connexion.

La plateforme ne connaît qu'un format de soumission, celui de l'API v2 de KoboToolbox.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core import dates
from core.templatetags.fr import nombre

NBSP = "\u00a0"  # espace insécable : avant « : » et à l'intérieur des guillemets
STATUS_UIDS = {
    "approved": "validation_status_approved",
    "not_approved": "validation_status_not_approved",
    "on_hold": "validation_status_on_hold",
}
STATUS_FROM_UID = {uid: status for status, uid in STATUS_UIDS.items()}
STATUS_LABELS = {"approved": "Approved", "not_approved": "Not Approved", "on_hold": "On Hold"}
STATUS_COLORS = {"approved": "#00ff00", "not_approved": "#ff0000", "on_hold": "#0000ff"}


class KoboError(Exception):
    """Kobo injoignable, réglages incomplets ou soumission introuvable."""


@dataclass(frozen=True)
class CheckStep:
    """Une ligne du test de connexion : un formulaire, le résultat, et quoi corriger."""

    label: str
    ok: bool
    detail: str


def submissions_label(count: int | None) -> str:
    """« 1 soumission », « 1 500 soumissions » ; certains serveurs ne donnent pas le nombre."""
    if count is None:
        return "nombre de soumissions inconnu"
    return f"{nombre(count)} soumission{'s' if count > 1 else ''}"


def validation_record(status: str, by_whom: str, at: datetime | None = None) -> dict:
    """Statut de validation au format de Kobo (champ `_validation_status`)."""
    return {
        "timestamp": int((at or dates.now()).timestamp()),
        "uid": STATUS_UIDS[status],
        "by_whom": by_whom,
        "color": STATUS_COLORS[status],
        "label": STATUS_LABELS[status],
    }
