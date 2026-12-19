"""Signaux du cœur : durée de la session selon le profil.

Sur le terrain (coopérative, membre, agent), le téléphone garde la session un mois : pas besoin de retaper le mot de
passe à chaque passage de réseau. Au bureau (PAM, sous-bureau, agences), la session dure une journée de travail.
Un compte désactivé perd aussitôt sa session, quelle que soit sa durée."""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from core import permissions as perms

FIELD_ROLES = (perms.COOPERATIVE, perms.MEMBRE, perms.AGENT)


def session_seconds(user) -> int:
    if perms.role(user) in FIELD_ROLES:
        return settings.FIELD_SESSION_DAYS * 24 * 3600
    return settings.SESSION_COOKIE_AGE


@receiver(user_logged_in)
def set_session_length(sender, request, user, **kwargs) -> None:
    session = getattr(request, "session", None)
    if session is not None:
        session.set_expiry(session_seconds(user))
