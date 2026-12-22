"""Ce que la liaison Kobo demande au sous-bureau, en tête de l'accueil (point d'extension `todo`)."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext

from core import permissions as perms
from core.modules import Todo, counted


def _forms_to_update(user) -> list[Todo]:
    """Les formulaires dont une liste a changé depuis leur dépôt dans Kobo : les téléphones proposent l'ancienne."""
    from kobo.provisioning import forms_to_update

    if not perms.can_sync(user):
        return []
    stale = len(forms_to_update())
    if not stale:
        return []
    return [Todo(counted(stale, gettext("1 formulaire Kobo à mettre à jour"),
                         gettext("formulaires Kobo à mettre à jour")),
                 reverse("kobo:sync"), icon="synchroniser")]


def _visits_to_validate(user) -> list[Todo]:
    """Les visites de suivi reçues de Kobo que le sous-bureau doit valider ou mettre en attente."""
    from kobo.module import visits_to_validate

    if not perms.can_validate(user):
        return []
    waiting = visits_to_validate(user)
    if not waiting:
        return []
    return [Todo(counted(waiting, gettext("1 visite de suivi à valider"),
                         gettext("visites de suivi à valider")),
                 reverse("kobo:validation"), icon="visites")]


def for_user(user) -> list[Todo]:
    return [*_forms_to_update(user), *_visits_to_validate(user)]
