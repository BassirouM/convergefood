"""Colonne « Stock du magasin » de la vue Convergence (point d'extension `coverage`)."""
from __future__ import annotations

from collections import defaultdict

from django.utils.translation import gettext

from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from core.modules import counted
from stock.services import stock_lines


def coverage(cooperatives) -> Coverage:
    lines = defaultdict(list)
    for line in stock_lines(cooperatives):
        lines[line.cooperative.pk].append(line)
    cells = {}
    for coop in cooperatives:
        followed = lines.get(coop.pk, [])
        low = sum(1 for line in followed if line.low)
        items = counted(len(followed), gettext("1 article suivi"), gettext("articles suivis"))
        if not followed:
            cells[coop.pk] = Cell(MISSING, gettext("Pas de stock suivi"))
        elif low:
            cells[coop.pk] = Cell(WATCH, f"{items}, {counted(low, gettext('1 stock bas'), gettext('stocks bas'))}")
        else:
            cells[coop.pk] = Cell(ACTIVE, items)
    return Coverage("stock", gettext("Stock du magasin"), 50, cells)
