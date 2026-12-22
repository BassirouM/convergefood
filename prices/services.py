"""Calculs du module Prix : semaine affichée, tableau de la semaine, variations, courbes, alertes."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.urls import reverse
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.templatetags.fr import date_fr, nombre, pct as pct_text, signe_pct
from plans.models import Market
from prices.models import SECTOR_PRODUCTS, PriceProduct, PriceRecord

ALERT_PCT = 15  # alerte au-delà de 15 % en valeur absolue
STABLE_PCT = 1  # « stable » en dessous de 1 %
WEEKS_SHOWN = 12
WEEK = timedelta(days=7)
UP, DOWN, STABLE = "hausse", "baisse", "stable"
DIRECTION_LABELS = {UP: gettext_lazy("hausse"), DOWN: gettext_lazy("baisse"), STABLE: gettext_lazy("stable")}


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weeks(at: date | None = None, limit: int | None = None) -> list[date]:
    """Semaines relevées au plus tard à la date donnée (par défaut J), de la plus récente à la plus ancienne."""
    query = (PriceRecord.objects.filter(week__lte=at or dates.today()).order_by("-week")
             .values_list("week", flat=True).distinct())
    return list(query[:limit] if limit else query)


def latest_week(at: date | None = None) -> date | None:
    found = weeks(at, limit=1)
    return found[0] if found else None


def variation_pct(previous: int, current: int) -> int:
    """(prix de la semaine − prix de la semaine précédente) ÷ prix de la semaine précédente × 100,
    entier arrondi (0,5 vers le haut), avec son signe."""
    return int(_raw(previous, current).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _raw(previous: int, current: int) -> Decimal:
    return Decimal(current - previous) * 100 / Decimal(previous)


@dataclass(frozen=True)
class Variation:
    previous: int
    current: int

    @property
    def raw(self) -> Decimal:
        return _raw(self.previous, self.current)

    @property
    def pct(self) -> int:
        return variation_pct(self.previous, self.current)

    @property
    def direction(self) -> str:
        if abs(self.raw) < STABLE_PCT:
            return STABLE
        return UP if self.raw > 0 else DOWN

    @property
    def flagged(self) -> bool:
        return abs(self.raw) > ALERT_PCT

    @property
    def direction_label(self) -> str:
        """« hausse », « baisse » ou « stable », dans la langue de la page."""
        return str(DIRECTION_LABELS[self.direction])

    @property
    def css(self) -> str:
        return {UP: "up", DOWN: "down", STABLE: "flat"}[self.direction]

    @property
    def text(self) -> str:
        """« +18 % », « −16 % » ou « stable »."""
        return str(DIRECTION_LABELS[STABLE]) if self.direction == STABLE else signe_pct(self.pct)


def variation(previous: int | None, current: int | None) -> Variation | None:
    if not previous or current is None:
        return None
    return Variation(previous, current)


@dataclass(frozen=True)
class PriceCell:
    market: Market
    price: int | None
    variation: Variation | None


@dataclass(frozen=True)
class PriceRow:
    product: PriceProduct
    cells: tuple[PriceCell, ...]


@dataclass(frozen=True)
class PriceTable:
    week: date | None
    markets: tuple
    products: tuple
    rows: tuple[PriceRow, ...]

    @property
    def previous_week(self) -> date | None:
        return self.week - WEEK if self.week else None

    @property
    def flagged(self) -> list[tuple[PriceProduct, PriceCell]]:
        return [(row.product, cell) for row in self.rows for cell in row.cells
                if cell.variation is not None and cell.variation.flagged]

    @property
    def count(self) -> int:
        return sum(1 for row in self.rows for cell in row.cells if cell.price is not None)


def _prices(week: date, markets, products) -> dict[tuple[int, int], int]:
    records = PriceRecord.objects.filter(week=week, market__in=markets, product__in=products)
    return {(record.market_id, record.product_id): record.price for record in records}


def price_table(week: date | None = None, markets=None, products=None) -> PriceTable:
    """Produits en lignes, marchés en colonnes : prix de la semaine et variation sur une semaine."""
    week = week or latest_week()
    markets = tuple(Market.objects.all() if markets is None else markets)
    products = tuple(PriceProduct.objects.all() if products is None else products)
    now = _prices(week, markets, products) if week else {}
    before = _prices(week - WEEK, markets, products) if week else {}
    rows = []
    for product in products:
        cells = []
        for market in markets:
            key = (market.pk, product.pk)
            cells.append(PriceCell(market, now.get(key), variation(before.get(key), now.get(key))))
        rows.append(PriceRow(product, tuple(cells)))
    return PriceTable(week, markets, products, tuple(rows))


@dataclass(frozen=True)
class Series:
    market: Market
    prices: tuple[int | None, ...]


def product_history(product: PriceProduct, until: date | None = None, count: int = WEEKS_SHOWN,
                    markets=None) -> tuple[list[date], list[Series]]:
    """Les `count` dernières semaines relevées (de la plus ancienne à la plus récente), une série par marché."""
    week_list = sorted(weeks(until, limit=count))
    markets = list(Market.objects.all() if markets is None else markets)
    data = {(record.week, record.market_id): record.price
            for record in PriceRecord.objects.filter(product=product, week__in=week_list)}
    return week_list, [Series(market, tuple(data.get((week, market.pk)) for week in week_list)) for market in markets]


# --- Produits visibles et alertes ---------------------------------------------------------------------


def sector_products(sector: str):
    return PriceProduct.objects.filter(code__in=SECTOR_PRODUCTS.get(sector, ()))


def visible_products(user):
    """Produits suivis par le compte : tous pour les équipes, ceux de sa filière pour une coopérative."""
    if perms.is_cooperative(user):
        sectors = set(perms.scope_cooperatives(user).values_list("sector", flat=True))
        return PriceProduct.objects.filter(code__in=[code for sector in sectors for code in SECTOR_PRODUCTS.get(sector, ())])
    return PriceProduct.objects.all()


@dataclass(frozen=True)
class PriceChange:
    week: date
    market: Market
    product: PriceProduct
    variation: Variation


def strong_changes(week: date | None = None, products=None) -> list[PriceChange]:
    """Variations de plus de 15 % sur une semaine (dans l'ordre des marchés, puis des produits)."""
    table = price_table(week, products=products)
    changes = [PriceChange(table.week, cell.market, product, cell.variation) for product, cell in table.flagged]
    return sorted(changes, key=lambda change: (change.market.position, change.market.code, change.product.position))


def change_title(change: PriceChange) -> str:
    """« Oignon à Maroua : hausse de 18 % en une semaine (250 → 295 FCFA/kg). »"""
    found = change.variation
    word = DIRECTION_LABELS[UP if found.raw > 0 else DOWN]
    return gettext("%(product)s à %(market)s\u00a0: %(word)s de %(pct)s en une semaine (%(before)s → %(after)s %(unit)s).") % {
        "product": change.product.label, "market": change.market.name, "word": word, "pct": pct_text(abs(found.pct)),
        "before": nombre(found.previous), "after": nombre(found.current), "unit": change.product.unit}


def price_alerts(user=None, at: date | None = None, week: date | None = None, products=None) -> list:
    """Point d'extension « alerts » : une alerte « information » par variation de plus de 15 %."""
    from core.modules import INFO, Alert

    if products is None and user is not None:
        products = visible_products(user)
    week = week or latest_week(at)
    if week is None:
        return []
    return [Alert(
        type="variation_prix", level=INFO, title=change_title(change),
        detail=gettext("Semaine du %(week)s, comparée à la semaine du %(before)s.") % {
            "week": date_fr(change.week), "before": date_fr(change.week - WEEK)},
        url=reverse("prices:product", args=[change.product.code]) + f"?marche={change.market.code}",
        sort_key=(-abs(change.variation.raw), change.market.position, change.product.position),
    ) for change in strong_changes(week, products)]


def home_summary(user):
    from core.modules import Figure, Summary, plural

    week = latest_week()
    changes = strong_changes(week) if week else []
    markets, products = Market.objects.count(), PriceProduct.objects.count()
    note = gettext("Semaine du %(week)s.") % {"week": date_fr(week)} if week else ""
    return Summary(url=reverse("prices:table"), note=note, figures=(
        Figure(markets, plural(markets, gettext("marché suivi"), gettext("marchés suivis"))),
        Figure(products, plural(products, gettext("produit"), gettext("produits"))),
        Figure(len(changes), plural(len(changes), gettext("variation de plus de %(pct)s") % {"pct": pct_text(ALERT_PCT)},
                                    gettext("variations de plus de %(pct)s") % {"pct": pct_text(ALERT_PCT)}),
               alert=bool(changes)),
    ))


def coop_summary(cooperative):
    """Prix de la semaine, sur le marché de référence, des produits de la filière de la coopérative."""
    from core.modules import Figure, Summary

    market, week = cooperative.reference_market, latest_week()
    products = list(sector_products(cooperative.sector))
    if market is None or week is None or not products:
        return None
    table = price_table(week, markets=[market], products=products)
    figures = tuple(Figure(cell.price, gettext("%(unit)s, %(product)s à %(market)s") % {
        "unit": row.product.unit, "product": row.product.label[:1].lower() + row.product.label[1:], "market": market.name})
                    for row in table.rows for cell in row.cells if cell.price is not None)
    return Summary(url=reverse("prices:coop_tab"), label=gettext("Prix des marchés"), note=gettext("Semaine du %(week)s.") % {"week": date_fr(week)},
                   figures=figures)
