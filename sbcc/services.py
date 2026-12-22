"""Calculs du module « Nutrition et conseils » : chiffres des séances SBCC, conseils de la filière pour le mois."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models import Count, Max, Min, Sum
from django.urls import reverse
from django.utils.translation import gettext

from core import dates
from core import permissions as perms
from core.templatetags.fr import english, mois_fr, month_name
from plans.constants import SECTORS

MAX_PEOPLE = 2000
SECTOR_PHRASES = {"riz": "le riz", "mais": "le maïs", "sorgho": "le sorgho", "niebe": "le niébé",
                  "oignon": "l'oignon", "lait": "le lait", "oeufs": "les œufs"}
NBSP = "\u00a0"


def participants_error(women: int, men: int, youth: int) -> str:
    """Règle : jeunes ≤ femmes + hommes ; une séance compte au moins un participant."""
    total = women + men
    if total < 1:
        return gettext("aucun participant\u00a0: indiquez le nombre de femmes et d'hommes présents")
    if youth > total:
        return gettext("le nombre de jeunes (%(youth)s) ne peut pas dépasser le nombre de participants (%(total)s)") % {
            "youth": youth, "total": total}
    return ""


# --- séances ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ThemeRow:
    code: str
    label: str
    count: int
    people: int


@dataclass(frozen=True)
class KindRow:
    code: str
    label: str
    count: int


@dataclass(frozen=True)
class SessionStats:
    sessions: int
    women: int
    men: int
    youth: int
    by_theme: tuple
    first_day: date | None
    last_day: date | None
    by_kind: tuple = ()

    @property
    def participants(self) -> int:
        return self.women + self.men

    def _share(self, part: int) -> int:
        return round(100 * part / self.participants) if self.participants else 0

    @property
    def women_pct(self) -> int:
        return self._share(self.women)

    @property
    def youth_pct(self) -> int:
        return self._share(self.youth)

    @property
    def average(self) -> int:
        return round(self.participants / self.sessions) if self.sessions else 0


def session_stats(sessions) -> SessionStats:
    from sbcc.models import KINDS, THEMES

    sessions = sessions.order_by()
    totals = sessions.aggregate(n=Count("id"), w=Sum("women"), m=Sum("men"), y=Sum("youth"),
                                first=Min("day"), last=Max("day"))
    per_theme = {row["theme"]: row for row in sessions.values("theme").annotate(n=Count("id"), w=Sum("women"),
                                                                                 m=Sum("men"))}
    rows = [ThemeRow(code, label, per_theme.get(code, {}).get("n", 0),
                     (per_theme.get(code, {}).get("w") or 0) + (per_theme.get(code, {}).get("m") or 0))
            for code, label in THEMES.items()]
    rows.sort(key=lambda row: -row.count)  # tri stable : à égalité, l'ordre des thèmes
    per_kind = dict(sessions.values_list("kind").annotate(n=Count("id")))
    kinds = sorted((KindRow(code, label, per_kind.get(code, 0)) for code, label in KINDS.items()),
                   key=lambda row: -row.count)
    return SessionStats(totals["n"] or 0, totals["w"] or 0, totals["m"] or 0, totals["y"] or 0, tuple(rows),
                        totals["first"], totals["last"], tuple(kinds))


def session_months(sessions) -> list[tuple[str, str]]:
    """Mois où des séances ont eu lieu, du plus récent au plus ancien : (« 2027-04 », « avril 2027 »)."""
    return [(f"{day:%Y-%m}", mois_fr(day)) for day in sessions.order_by().dates("day", "month", order="DESC")]


def filter_sessions(sessions, values: dict):
    if values.get("theme"):
        sessions = sessions.filter(theme=values["theme"])
    if values.get("type"):
        sessions = sessions.filter(kind=values["type"])
    if values.get("periode"):
        year, month = values["periode"].split("-")
        sessions = sessions.filter(day__year=int(year), day__month=int(month))
    return sessions


# --- conseils par filière ------------------------------------------------------------------------------

def months_text(months: list[int]) -> str:
    """[3, 4, 5] → « de mars à mai » ; [9, 10] → « septembre et octobre » ; [11, 12, 1] → « de novembre à janvier »."""
    if not months or len(set(months)) == 12:
        return gettext("toute l'année")
    runs: list[list[int]] = []
    for month in sorted(set(months)):
        if runs and month == runs[-1][-1] + 1:
            runs[-1].append(month)
        else:
            runs.append([month])
    if len(runs) > 1 and runs[0][0] == 1 and runs[-1][-1] == 12:
        runs = [runs[-1] + runs[0]] + runs[1:-1]
    parts = []
    for run in runs:
        names = [month_name(month) for month in run]
        if len(names) == 1:
            parts.append(names[0])
        elif len(names) == 2:
            parts.append(gettext("%(names)s et %(last)s") % {"names": names[0], "last": names[1]})
        elif english():
            parts.append(f"from {names[0]} to {names[-1]}")
        else:
            start = f"d'{names[0]}" if names[0][0] in "aeiou" else f"de {names[0]}"
            parts.append(f"{start} à {names[-1]}")
    return ", ".join(parts)


def _months_until(months: list[int], month: int) -> int:
    return min(((value - month) % 12 for value in months), default=0)


@dataclass(frozen=True)
class AdviceCard:
    advice: object  # CropAdvice
    stock_note: str = ""  # « Stock de riz paddy bas : 350 kg, seuil 1 000 kg. »
    low_stock: object = None  # ligne de stock sous le seuil, pour la coopérative
    price_url: str = ""

    @property
    def code(self) -> str:
        return self.advice.code

    @property
    def sector(self) -> str:
        return self.advice.sector

    @property
    def title(self) -> str:
        return self.advice.title

    @property
    def text(self) -> str:
        return self.advice.text

    @property
    def month_list(self) -> list[int]:
        return self.advice.month_list

    @property
    def season(self) -> str:
        return months_text(self.advice.month_list)


@dataclass(frozen=True)
class AdviceSet:
    sector: str
    month: int
    now: list
    later: list

    @property
    def sector_label(self) -> str:
        return SECTORS.get(self.sector, self.sector)

    @property
    def month_label(self) -> str:
        return month_name(self.month)

    @property
    def sector_phrase(self) -> str:
        """« le riz », « l'oignon », « les œufs »."""
        if english():
            return str(self.sector_label)
        return SECTOR_PHRASES.get(self.sector, self.sector_label)


def _low_stock_lines(cooperative) -> dict:
    if cooperative is None or not perms.module_enabled("stocks"):
        return {}
    from stock.services import low_stocks

    return {line.item.code: line for line in low_stocks([cooperative])}


def _card(advice, cooperative, lows: dict) -> AdviceCard:
    line = lows.get(advice.stock_item) if advice.stock_item else None
    note = ""
    if line is not None:
        from stock.services import of_label, quantity_text

        unit = line.item.unit
        note = gettext("Stock %(item)s bas\u00a0: %(balance)s, seuil %(threshold)s.") % {
            "item": line.item.label if english() else of_label(line.item),
            "balance": quantity_text(line.balance, unit), "threshold": quantity_text(line.threshold, unit)}
    price_url = ""
    if advice.price_product and perms.module_enabled("prix"):
        price_url = reverse("prices:product", args=[advice.price_product])
        market = getattr(cooperative, "reference_market", None) if cooperative is not None else None
        if market is not None:
            price_url += f"?marche={market.code}"
    return AdviceCard(advice=advice, stock_note=note, low_stock=line, price_url=price_url)


def advice_for(cooperative=None, month: int | None = None, sector: str | None = None) -> AdviceSet:
    """Conseils publiés de la filière : ceux du mois d'abord (saisonniers, puis valables toute l'année),
    les autres du plus proche au plus lointain. Pour une coopérative, chaque conseil lié à un article
    signale son stock bas et mène aux prix de son marché de référence."""
    from core import review
    from sbcc.models import CropAdvice

    sector = sector or getattr(cooperative, "sector", "")
    month = month or dates.today().month
    lows = _low_stock_lines(cooperative)
    now, later = [], []
    for advice in review.published(CropAdvice.objects.filter(sector=sector)):
        card = _card(advice, cooperative, lows)
        (now if not card.month_list or month in card.month_list else later).append(card)
    now.sort(key=lambda card: (not card.month_list, card.advice.position))
    later.sort(key=lambda card: (_months_until(card.month_list, month), card.advice.position))
    return AdviceSet(sector=sector, month=month, now=now, later=later)


# --- points d'extension du catalogue de modules ---------------------------------------------------------

def _plural(count: int, singular: str, plural: str) -> str:
    from core.modules import plural as agreed

    return agreed(count, singular, plural)


def home_summary(user):
    from core.modules import Figure, Summary
    from sbcc.models import SbccSession

    stats = session_stats(SbccSession.objects.filter(cooperative__in=perms.scope_cooperatives(user)))
    note = (gettext("Dont %(youth)s jeunes de 15 à 35 ans.") % {"youth": stats.youth}
            if stats.sessions else gettext("Aucune séance reçue de Kobo."))
    return Summary(url=reverse("sbcc:home"), note=note, figures=(
        Figure(stats.sessions, _plural(stats.sessions, gettext("séance de sensibilisation"),
                                       gettext("séances de sensibilisation"))),
        Figure(stats.women, _plural(stats.women, gettext("femme"), gettext("femmes"))),
        Figure(stats.men, _plural(stats.men, gettext("homme"), gettext("hommes"))),
    ))


def coop_summary(cooperative):
    from core.modules import Figure, Summary
    from sbcc.models import SbccSession

    stats = session_stats(SbccSession.objects.filter(cooperative=cooperative))
    advice = advice_for(cooperative)
    count = len(advice.now)
    month = {"month": advice.month_label}
    return Summary(url=reverse("sbcc:coop_tab"), label=gettext("Conseils"),
                   note=gettext("Filière %(sector)s.") % {"sector": advice.sector_label}, figures=(
        Figure(count, _plural(count, gettext("conseil pour %(month)s") % month,
                              gettext("conseils pour %(month)s") % month)),
        Figure(stats.sessions, _plural(stats.sessions, gettext("séance SBCC"), gettext("séances SBCC"))),
        Figure(stats.participants, _plural(stats.participants, gettext("participant"), gettext("participants"))),
    ))
