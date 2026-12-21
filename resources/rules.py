"""Qui voit et qui ajoute les ressources du projet."""
from __future__ import annotations

from core import permissions as perms

READERS = (perms.ADMIN, perms.SUIVI, perms.LECTEUR, perms.AGENCY_ADMIN)


def can_view(user) -> bool:
    """La coordination, les agences des Nations unies, le MINADER et les autres institutions. Ni les coopératives, ni
    les agents de terrain."""
    return perms.role(user) in READERS


def can_add(user) -> bool:
    """La coordination ajoute ; l'administrateur d'une agence propose, et la coordination valide."""
    return can_view(user) and perms.can_propose_content(user)


def can_decide(user) -> bool:
    """Publier ou renvoyer la proposition d'une agence : la coordination."""
    return perms.can_review_content(user)


def can_remove(user, item=None) -> bool:
    """La coordination retire toute ressource ; une agence retire sa proposition tant qu'elle n'est pas publiée."""
    if perms.is_pam(user):
        return True
    if item is None or not can_add(user) or item.is_published:
        return False
    organization = perms.user_organization(user)
    return bool(organization) and item.organization == organization
