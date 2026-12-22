"""Données de référence : partenaires et marchés, avec leurs codes."""
from __future__ import annotations

from django.utils.translation import gettext_lazy

from plans.models import Market, Partner

PARTNERS = {"A": "Partenaire A", "B": "Partenaire B"}

# Noms courts, utilisés dans les tableaux et les alertes (« Oignon à Maroua »).
MARKETS = {
    "MAR": "Maroua",
    "YAG": "Yagoua",
    "KOU": "Kousseri",
    "MOK": "Mokolo",
    "MOR": "Mora",
    "KAE": "Kaélé",
}


def ensure_partners() -> None:
    for code, name in PARTNERS.items():
        Partner.objects.get_or_create(code=code, defaults={"name": name})


def ensure_markets() -> None:
    for position, (code, name) in enumerate(MARKETS.items(), start=1):
        Market.objects.update_or_create(code=code, defaults={"name": name, "position": position})


def load_markets() -> int:
    """Liste de référence : ajoute les marchés absents, garde un nom corrigé par la coordination."""
    added = 0
    for position, (code, name) in enumerate(MARKETS.items(), start=1):
        added += Market.objects.get_or_create(code=code, defaults={"name": name, "position": position})[1]
    return added


def references() -> list:
    """Les marchés servent aux plans (marché de référence) et aux relevés de prix, dès avant le premier import."""
    from core.references import Reference

    return [Reference(gettext_lazy("marchés"), Market.objects.count, load_markets)]
