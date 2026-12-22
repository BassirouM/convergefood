"""Ce que les ressources demandent à la coordination, en tête de son accueil (point d'extension `todo`)."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext

from core.modules import Todo, counted
from resources import services


def for_user(user) -> list[Todo]:
    waiting = services.pending_count(user)
    if not waiting:
        return []
    return [Todo(counted(waiting, gettext("1 ressource proposée par une agence à valider"),
                         gettext("ressources proposées par les agences à valider")), reverse("resources:library"), icon="verifie")]
