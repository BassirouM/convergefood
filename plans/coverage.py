"""Colonne « Plan d'engagement » de la vue Convergence (point d'extension `coverage`)."""
from __future__ import annotations

from core import dates
from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from core.modules import counted
from plans.constants import NO_VISIT_DAYS
from plans.models import Cooperative
from plans.services import LATE, dashboard_data


def coverage(cooperatives) -> Coverage:
    at = dates.today()
    data = dashboard_data(Cooperative.objects.filter(pk__in=[coop.pk for coop in cooperatives]), at)
    cells = {}
    for row in data.by_coop:
        if not row.total:
            cells[row.cooperative.pk] = Cell(MISSING, "Pas de plan chargé")
            continue
        done = f"{row.pct}\u00a0% réalisés"
        late = row.counts.get(LATE, 0)
        days = (at - row.last_visit).days if row.last_visit else None
        if late:
            cells[row.cooperative.pk] = Cell(WATCH, f"{done}, {counted(late, '1 en retard', 'en retard')}")
        elif days is None:
            cells[row.cooperative.pk] = Cell(WATCH, f"{done}, aucune visite")
        elif days > NO_VISIT_DAYS:
            cells[row.cooperative.pk] = Cell(WATCH, f"{done}, pas de visite depuis {days}\u00a0jours")
        else:
            cells[row.cooperative.pk] = Cell(ACTIVE, done)
    return Coverage("plans", "Plan d'engagement", 10, cells)
