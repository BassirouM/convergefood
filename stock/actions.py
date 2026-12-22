"""Ce que le module Stocks propose sur l'accueil de la coopérative (point d'extension `coop_actions`)."""
from django.urls import reverse
from django.utils.translation import gettext

from core import permissions as perms
from core.modules import Action


def coop_actions(user, cooperative) -> list[Action]:
    if not perms.can_edit_stock(user, cooperative):
        return []
    return [
        Action(gettext("Entrée de stock"), reverse("stock:movement_add", args=[cooperative.code, "entree"]), icon="entree-stock",
               order=20),
        Action(gettext("Sortie de stock"), reverse("stock:movement_add", args=[cooperative.code, "sortie"]), icon="sortie-stock",
               order=21),
    ]
