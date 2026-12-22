"""Colonne « Prix des marchés » de la vue Convergence (point d'extension `coverage`) : la coopérative a un marché
de référence, et les prix de sa filière y ont été relevés la semaine dernière."""
from __future__ import annotations

from django.utils.translation import gettext

from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from prices.models import PriceRecord
from prices.services import latest_week, sector_products


def coverage(cooperatives) -> Coverage:
    week = latest_week()
    recorded = set()
    if week is not None:
        recorded = set(PriceRecord.objects.filter(week=week).values_list("market_id", "product_id"))
    cells = {}
    for coop in cooperatives:
        market = coop.reference_market
        if market is None:
            cells[coop.pk] = Cell(MISSING, gettext("Pas de marché de référence"))
            continue
        products = [product.pk for product in sector_products(coop.sector)]
        if any((market.pk, product) in recorded for product in products):
            cells[coop.pk] = Cell(ACTIVE, gettext("Prix de la semaine à %(market)s") % {"market": market.name})
        else:
            cells[coop.pk] = Cell(WATCH, gettext("Pas de prix cette semaine à %(market)s") % {"market": market.name})
    return Coverage("prices", gettext("Prix des marchés"), 60, cells)
