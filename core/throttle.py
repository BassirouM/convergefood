"""Limites d'essais (connexion, demande d'accès, code à usage unique).

Les compteurs sont dans la base : ils valent pour tous les processus de l'application et survivent à un redémarrage.
Ni l'identifiant tapé ni l'adresse du visiteur ne sont gardés en clair, seulement une empreinte.
"""
from __future__ import annotations

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from core.models import RateLimit

SALT = "convergefood.throttle"


def _key(scope: str, identifier: str) -> str:
    return salted_hmac(SALT, f"{scope}:{identifier.strip().lower()}", algorithm="sha256").hexdigest()


def count(scope: str, identifier: str) -> int:
    """Nombre d'essais encore comptés pour cet identifiant."""
    current = (RateLimit.objects.filter(key=_key(scope, identifier), expires_at__gt=timezone.now())
               .values_list("count", flat=True).first())
    return current or 0


def hit(scope: str, identifier: str, window_seconds: int) -> int:
    """Compte un essai et renvoie le total. Le compteur s'efface `window_seconds` après le dernier essai."""
    now = timezone.now()
    key = _key(scope, identifier)
    expires_at = now + timedelta(seconds=window_seconds)
    with transaction.atomic():
        RateLimit.objects.filter(expires_at__lte=now).delete()  # ménage : les compteurs échus
        if not RateLimit.objects.filter(key=key).update(count=F("count") + 1, expires_at=expires_at):
            try:
                with transaction.atomic():
                    RateLimit.objects.create(key=key, scope=scope, count=1, expires_at=expires_at)
            except IntegrityError:  # créé au même instant par une autre requête
                RateLimit.objects.filter(key=key).update(count=F("count") + 1, expires_at=expires_at)
    return count(scope, identifier)


def clear(scope: str, identifier: str) -> None:
    RateLimit.objects.filter(key=_key(scope, identifier)).delete()
