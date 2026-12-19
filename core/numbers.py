"""Calculs numériques communs (une seule fonction de pourcentage pour toute l'application)."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def round_half_up(value: Decimal | float | int) -> int:
    """Arrondi à l'entier le plus proche, 0,5 vers le haut (en valeur absolue)."""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def pct(num: int | Decimal, den: int | Decimal) -> int:
    """Pourcentage entier num ÷ den × 100, arrondi au plus proche (0,5 vers le haut) ; 0 si den vaut 0."""
    if not den:
        return 0
    return round_half_up(Decimal(num) * 100 / Decimal(den))
