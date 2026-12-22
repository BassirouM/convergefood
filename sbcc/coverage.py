"""Colonne « Séances de nutrition » de la vue Convergence (point d'extension `coverage`)."""
from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, Max, Sum
from django.utils.translation import gettext

from core import dates
from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from core.modules import counted
from core.templatetags.fr import date_fr
from sbcc.models import SbccSession

RECENT_DAYS = 90  # une séance au moins par trimestre


def coverage(cooperatives) -> Coverage:
    ids = [coop.pk for coop in cooperatives]
    today = dates.today()
    rows = {row["cooperative_id"]: row for row in SbccSession.objects.filter(cooperative_id__in=ids, day__lte=today)
            .values("cooperative_id").annotate(sessions=Count("pk"), women=Sum("women"), men=Sum("men"),
                                               last=Max("day"))}
    cells = {}
    for coop in cooperatives:
        row = rows.get(coop.pk)
        if row is None:
            cells[coop.pk] = Cell(MISSING, gettext("Aucune séance"))
        elif row["last"] < today - timedelta(days=RECENT_DAYS):
            cells[coop.pk] = Cell(WATCH, gettext("Dernière séance le %(date)s") % {"date": date_fr(row["last"])})
        else:
            people = (row["women"] or 0) + (row["men"] or 0)
            sessions = counted(row["sessions"], gettext("1 séance"), gettext("séances"))
            participants = counted(people, gettext("1 participant"), gettext("participants"))
            cells[coop.pk] = Cell(ACTIVE, f"{sessions}, {participants}")
    return Coverage("sbcc", gettext("Séances de nutrition"), 40, cells)
