"""Listes de référence des modules : articles de stock, produits des relevés de prix, marchés…

Ce ne sont pas des données de démonstration : la production en a besoin dès le premier jour. Les textes d'exemple
du module Nutrition et conseils font exception : seul le site de démonstration les charge. Chaque module
actif les déclare (point d'extension `references`, qui renvoie des `Reference`). La commande
`charger_referentiels`, ou le bouton de la page « Modules » pour le super administrateur, ajoute ce qui manque
sans changer ce qui existe : un libellé corrigé par la coordination dans l'administration est gardé."""
from __future__ import annotations

import csv
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from core import modules


@dataclass(frozen=True)
class Reference:
    label: str  # « articles de stock » : se lit après « Liste des »
    count: Callable[[], int]
    load: Callable[[], int]  # ajoute ce qui manque ; renvoie le nombre d'éléments ajoutés


def csv_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def add_missing(model, rows: list[dict], key: str, defaults: Callable[[int, dict], dict]) -> int:
    """Crée les éléments absents (repérés par leur code), dans l'ordre du fichier ; ne touche pas aux autres."""
    added = 0
    for index, row in enumerate(rows):
        _item, created = model.objects.get_or_create(code=row[key], defaults=defaults(index, row))
        added += created
    return added


def references() -> list[Reference]:
    return [reference for result in modules.run_hooks("references") for reference in (result or ())]


def missing() -> list[Reference]:
    return [reference for reference in references() if not reference.count()]


def load_all() -> list[tuple[Reference, int]]:
    return [(reference, reference.load()) for reference in references()]


def todo(user) -> list:
    """Base neuve : le super administrateur voit les listes vides, avec le bouton qui les charge."""
    from django.urls import reverse
    from django.utils.translation import gettext

    from core import permissions as perms

    if not perms.can_load_references(user):
        return []
    empty = missing()
    if not empty:
        return []
    labels = ", ".join(str(reference.label) for reference in empty)
    return [modules.Todo(gettext("Listes de référence à charger\u00a0: %(labels)s") % {"labels": labels},
                         reverse("core:modules") + "#referentiels")]
