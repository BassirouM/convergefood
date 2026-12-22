"""Ce que les contenus de conseil demandent à chaque compte, en tête de l'accueil (point d'extension `todo`), et le
nombre affiché sur l'entrée « Contenus » du menu."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext

from core import permissions as perms
from core import review
from core.modules import Todo, counted

NBSP = "\u00a0"


def _count(status: str, organization: str | None = None) -> int:
    from sbcc.models import CropAdvice, SbccMessage

    total = 0
    for model in (SbccMessage, CropAdvice):
        queryset = model.objects.filter(review_status=status)
        if organization is not None:
            queryset = queryset.filter(organization=organization)
        total += queryset.count()
    return total


def for_user(user) -> list[Todo]:
    if not perms.can_propose_content(user):
        return []
    url = reverse("sbcc:contents")
    if perms.can_review_content(user):
        waiting = _count(review.PENDING)
        return [Todo(counted(waiting, gettext("1 contenu à valider"), gettext("contenus à valider")),
                     url, icon="message")] if waiting else []
    organization = perms.user_organization(user)
    items = []
    returned = _count(review.RETURNED, organization)
    if returned:
        items.append(Todo(counted(returned, gettext("1 proposition renvoyée par la coordination\u00a0: à corriger"),
                                  gettext("propositions renvoyées par la coordination\u00a0: à corriger")), url, icon="retour"))
    waiting = _count(review.PENDING, organization)
    if waiting:
        items.append(Todo(counted(waiting, gettext("1 proposition attend la validation de la coordination"),
                                  gettext("propositions attendent la validation de la coordination")),
                          url, action=False, icon="horloge"))
    return items


def badge(user) -> int:
    """À valider pour le PAM ; à corriger pour l'administrateur d'une agence."""
    if perms.can_review_content(user):
        return _count(review.PENDING)
    if perms.can_propose_content(user):
        return _count(review.RETURNED, perms.user_organization(user))
    return 0
