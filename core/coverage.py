"""Point d'extension `coverage(cooperatives)` : ce que chaque module apporte à chaque coopérative.

La vue « Convergence » montre, pour chaque coopérative, les interventions du programme qui la touchent déjà.
Chaque module actif qui fournit ce point d'extension renvoie une colonne (`Coverage`) : une case par coopérative,
avec un état et quelques mots. Un nouveau module ajoute sa colonne sans toucher au reste de la plateforme.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.utils.translation import gettext_lazy

ACTIVE, WATCH, MISSING = "actif", "a_suivre", "absent"
STATE_LABELS = {ACTIVE: gettext_lazy("En place"), WATCH: gettext_lazy("À suivre"),
                MISSING: gettext_lazy("Absente")}  # l'intervention
STATE_ICONS = {ACTIVE: "ok", WATCH: "attention", MISSING: "fermer"}


@dataclass(frozen=True)
class Cell:
    state: str
    text: str = ""

    @property
    def label(self) -> str:
        return STATE_LABELS[self.state]

    @property
    def icon(self) -> str:
        return STATE_ICONS[self.state]


EMPTY = Cell(MISSING)


@dataclass(frozen=True)
class Coverage:
    """La colonne d'un module : son nom court, sa place, une case par coopérative (clé : identifiant)."""

    key: str
    label: str
    order: int
    cells: dict = field(default_factory=dict)

    def cell(self, cooperative) -> Cell:
        return self.cells.get(cooperative.pk, EMPTY)
