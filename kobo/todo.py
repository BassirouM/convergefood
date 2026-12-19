"""Ce que la liaison Kobo demande au sous-bureau, en tête de l'accueil (point d'extension `todo`)."""
from __future__ import annotations

from django.urls import reverse

from core import permissions as perms
from core.modules import Todo, counted


def for_user(user) -> list[Todo]:
    """Les visites de suivi reçues de Kobo que le sous-bureau doit valider ou mettre en attente."""
    from kobo.module import visits_to_validate

    if not perms.can_validate(user):
        return []
    waiting = visits_to_validate(user)
    if not waiting:
        return []
    return [Todo(counted(waiting, "1 visite de suivi à valider", "visites de suivi à valider"),
                 reverse("kobo:validation"), icon="visites")]
