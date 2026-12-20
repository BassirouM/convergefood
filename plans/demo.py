"""Données de démonstration du module « Plans d'engagement » ajoutées après les comptes."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model

from core import dates
from plans.models import Commitment, ProgressDeclaration

FOLDER = "declarations"


def reset() -> None:
    from core.demo import clear_media_folder

    ProgressDeclaration.objects.all().delete()
    clear_media_folder(FOLDER)


def finish() -> str:
    """Une déclaration de la coopérative Espoir attend la vérification de la coordination. Elle n'est pas
    confirmée : les chiffres attendus de la démonstration ne bougent pas."""
    author = get_user_model().objects.filter(username="coop.esp").first()
    commitment = Commitment.objects.filter(code="ESP-07").first()
    if author is None or commitment is None:
        return ""
    ProgressDeclaration.objects.filter(commitment=commitment).delete()
    ProgressDeclaration.objects.create(
        commitment=commitment, state="en_cours", value=Decimal("8"), declared_by=author,
        declared_at=dates.at_time(dates.today() - timedelta(days=1), 17, 40),
        comment="Deuxième livraison de 1,5 t au magasin de la coopérative, bon de livraison n°\u00a0214.",
    )
    return "Plans : 1 déclaration d'avancement en attente de la vérification de la coordination (ESP-07)."
