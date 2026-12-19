"""Soldes, fiche de stock, stocks bas et alertes. Tout se recalcule à partir des mouvements."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Max, Sum
from django.urls import reverse

from core import dates
from core import permissions as perms
from core.modules import MEDIUM, Alert
from core.templatetags.fr import date_fr, nombre
from stock.models import IN, OUT, StockItem, StockMovement, StockThreshold

ZERO = Decimal(0)
NBSP = "\u00a0"
VOWELS = "aàâäeéèêëiîïoôöuùûüyhœæ"


def quantity_text(value, unit: str) -> str:
    """« 3 000 kg », « 2 sacs de 50 kg »."""
    return f"{nombre(value)}{NBSP}{unit}"


def of_label(item: StockItem) -> str:
    """« de riz paddy », « d'aliment volaille », « d'œufs »."""
    label = item.label[:1].lower() + item.label[1:]
    return f"d'{label}" if label[:1] in VOWELS else f"de {label}"


def _movements(cooperative, item):
    return StockMovement.objects.filter(cooperative=cooperative, item=item)


def balance(cooperative, item, at: date | None = None) -> Decimal:
    """Entrées − sorties jusqu'à la date incluse."""
    at = at or dates.today()
    rows = _movements(cooperative, item).filter(day__lte=at).order_by().values("kind").annotate(total=Sum("quantity"))
    totals = {row["kind"]: row["total"] or ZERO for row in rows}
    return totals.get(IN, ZERO) - totals.get(OUT, ZERO)


def balances(cooperative_ids, at: date | None = None) -> dict[tuple[int, int], Decimal]:
    at = at or dates.today()
    result: dict[tuple[int, int], Decimal] = defaultdict(lambda: ZERO)
    rows = (StockMovement.objects.filter(cooperative_id__in=cooperative_ids, day__lte=at).order_by()
            .values("cooperative_id", "item_id", "kind").annotate(total=Sum("quantity")))
    for row in rows:
        signed = row["total"] if row["kind"] == IN else -row["total"]
        result[(row["cooperative_id"], row["item_id"])] += signed
    return dict(result)


@dataclass(frozen=True)
class StockLine:
    cooperative: object
    item: StockItem
    balance: Decimal
    threshold: Decimal | None
    last_day: date | None

    @property
    def low(self) -> bool:
        return self.threshold is not None and self.balance < self.threshold

    @property
    def state(self) -> str:
        return "bas" if self.low else "correct"


def stock_lines(cooperatives, at: date | None = None) -> list[StockLine]:
    """Une ligne par article suivi (seuil ou mouvement) dans chaque coopérative."""
    at = at or dates.today()
    coops = {coop.pk: coop for coop in cooperatives}
    thresholds = {(row.cooperative_id, row.item_id): row.threshold
                  for row in StockThreshold.objects.filter(cooperative_id__in=coops)}
    sums = balances(coops, at)
    last = {(row["cooperative_id"], row["item_id"]): row["last"] for row in
            StockMovement.objects.filter(cooperative_id__in=coops, day__lte=at).order_by()
            .values("cooperative_id", "item_id").annotate(last=Max("day"))}
    items = {item.pk: item for item in StockItem.objects.all()}
    lines = [StockLine(coops[coop_id], items[item_id], sums.get((coop_id, item_id), ZERO),
                       thresholds.get((coop_id, item_id)), last.get((coop_id, item_id)))
             for coop_id, item_id in set(thresholds) | set(sums) if coop_id in coops and item_id in items]
    lines.sort(key=lambda line: (line.cooperative.name, line.item.position, line.item.label))
    return lines


def low_stocks(cooperatives, at: date | None = None) -> list[StockLine]:
    return [line for line in stock_lines(cooperatives, at) if line.low]


def exit_error(cooperative, item, day: date, quantity: Decimal) -> str | None:
    """Une sortie ne peut pas rendre le solde négatif, ni à sa date ni plus tard ; renvoie le message ou None."""
    available = balance(cooperative, item, day)
    if quantity > available:
        return f"Sortie impossible{NBSP}: le solde au {date_fr(day)} est de {quantity_text(available, item.unit)}."
    running = available - quantity
    for movement in _movements(cooperative, item).filter(day__gt=day).order_by("day", "kind", "kobo_id"):
        running += movement.signed
        if running < 0:
            return (f"Sortie impossible{NBSP}: avec cette sortie, le solde deviendrait négatif le "
                    f"{date_fr(movement.day)} ({quantity_text(running, item.unit)}).")
    return None


# --- Fiche de stock -------------------------------------------------------------------------------


@dataclass(frozen=True)
class CardLine:
    day: date
    label: str
    entry: Decimal | None
    exit: Decimal | None
    balance: Decimal


@dataclass(frozen=True)
class StockCard:
    cooperative: object
    item: StockItem
    start: date
    end: date
    threshold: Decimal | None
    opening: Decimal
    lines: tuple[CardLine, ...]
    total_in: Decimal
    total_out: Decimal

    @property
    def closing(self) -> Decimal:
        return self.lines[-1].balance if self.lines else self.opening


def stock_card(cooperative, item, start: date | None = None, end: date | None = None) -> StockCard:
    """Fiche de stock d'un article : solde au début de la période, mouvements et solde cumulé, totaux."""
    today = dates.today()
    end = min(end or today, today)
    if start is None:
        start = _movements(cooperative, item).order_by("day").values_list("day", flat=True).first() or end
    start = min(start, end)
    opening = balance(cooperative, item, start - timedelta(days=1))
    running, total_in, total_out, lines = opening, ZERO, ZERO, []
    for movement in _movements(cooperative, item).filter(day__gte=start, day__lte=end).order_by("day", "kind", "kobo_id"):
        running += movement.signed
        if movement.kind == IN:
            total_in += movement.quantity
        else:
            total_out += movement.quantity
        lines.append(CardLine(movement.day, movement.label, movement.quantity if movement.kind == IN else None,
                              movement.quantity if movement.kind == OUT else None, running))
    threshold = (StockThreshold.objects.filter(cooperative=cooperative, item=item)
                 .values_list("threshold", flat=True).first())
    return StockCard(cooperative, item, start, end, threshold, opening, tuple(lines), total_in, total_out)


# --- Alertes (point d'extension) ------------------------------------------------------------------


def stock_alerts(user, at: date | None = None) -> list[Alert]:
    """« Avenir : stock de riz paddy bas (350 kg, seuil 1 000 kg). » pour les coopératives du compte."""
    alerts = []
    for line in low_stocks(perms.alert_cooperatives(user), at):
        unit = line.item.unit
        alerts.append(Alert(
            type="stock_bas", level=MEDIUM,
            title=(f"{line.cooperative.name}{NBSP}: stock {of_label(line.item)} bas "
                   f"({quantity_text(line.balance, unit)}, seuil {quantity_text(line.threshold, unit)})."),
            detail=(f"Dernier mouvement le {date_fr(line.last_day)}." if line.last_day else "Aucun mouvement enregistré."),
            url=(reverse("stock:coop_tab") if perms.is_cooperative(user)
                 else reverse("stock:cooperative", args=[line.cooperative.code])),
            cooperative=line.cooperative,
            sort_key=(line.cooperative.name, line.item.position),
        ))
    return alerts


def coop_summary(cooperative):
    """Chiffres du module sur l'accueil d'une coopérative : articles suivis, stocks bas."""
    from core.modules import Figure, Summary, plural

    lines = stock_lines([cooperative])
    low = sum(1 for line in lines if line.low)
    return Summary(url=reverse("stock:coop_tab"), label="Stock du magasin", figures=(
        Figure(len(lines), plural(len(lines), "article suivi", "articles suivis")),
        Figure(low, "stock bas" if low <= 1 else "stocks bas", alert=low > 0),
    ))


def home_summary(user):
    from core.modules import Figure, Summary, plural

    lines = stock_lines(perms.scope_cooperatives(user))
    low = sum(1 for line in lines if line.low)
    coops = len({line.cooperative.pk for line in lines})
    return Summary(url=reverse("stock:list"), figures=(
        Figure(len(lines), plural(len(lines), "stock suivi", "stocks suivis")),
        Figure(coops, plural(coops, "coopérative", "coopératives")),
        Figure(low, "stock bas" if low <= 1 else "stocks bas", alert=low > 0),
    ))
