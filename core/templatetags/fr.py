"""Filtres de typographie française : 42 %, 1 500, 6,5, 19 avril 2027, 1er mars, 19 jours, 8 h 12."""
from __future__ import annotations

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template

from core.dates import DOUALA

register = template.Library()

NBSP = " "
MINUS = "−"
MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]
MONTHS_SHORT = [
    "janv.", "févr.", "mars", "avr.", "mai", "juin",
    "juil.", "août", "sept.", "oct.", "nov.", "déc.",
]
WEEKDAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def _as_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(DOUALA)
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _day_label(day: date) -> str:
    return "1er" if day.day == 1 else str(day.day)


@register.filter
def date_fr(value, style: str = "") -> str:
    """« 19 avril 2027 » ; style « court » : « 1er mars » ; « long » : « lundi 19 avril 2027 »."""
    day = _as_date(value)
    if day is None:
        return ""
    text = f"{_day_label(day)} {MONTHS[day.month - 1]}"
    if style == "court":
        return text
    text = f"{text} {day.year}"
    if style == "long":
        return f"{WEEKDAYS[day.weekday()]} {text}"
    return text


@register.filter
def mois_fr(value, style: str = "") -> str:
    """« avril 2027 » ; style « court » : « avr. »."""
    day = _as_date(value)
    if day is None:
        return ""
    if style == "court":
        return MONTHS_SHORT[day.month - 1]
    if style == "seul":
        return MONTHS[day.month - 1]
    return f"{MONTHS[day.month - 1]} {day.year}"


@register.filter
def heure_fr(value) -> str:
    """« 8 h 12 », « 7 h 00 »."""
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is not None:
        value = value.astimezone(DOUALA)
    return f"{value.hour} h {value.minute:02d}"


@register.filter
def date_heure_fr(value, style: str = "") -> str:
    """« 19 avril 2027 à 8 h 12 » (style « court » : « 19 avril à 8 h 12 »)."""
    if not isinstance(value, datetime):
        return ""
    return f"{date_fr(value, style)} à {heure_fr(value)}"


def _group_thousands(digits: str) -> str:
    parts = []
    while len(digits) > 3:
        parts.insert(0, digits[-3:])
        digits = digits[:-3]
    parts.insert(0, digits)
    return NBSP.join(parts)


@register.filter
def nombre(value, decimals=None) -> str:
    """« 1 500 », « 6,5 », « 10 » (zéros inutiles retirés)."""
    if value is None or value == "":
        return ""
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    if decimals not in (None, ""):
        number = number.quantize(Decimal(1).scaleb(-int(decimals)), rounding=ROUND_HALF_UP)
    sign = MINUS if number < 0 else ""
    text = format(abs(number), "f")
    integer, _, fraction = text.partition(".")
    fraction = fraction.rstrip("0")
    result = sign + _group_thousands(integer)
    if fraction:
        result += "," + fraction
    return result


@register.filter
def pct(value) -> str:
    """« 42 % » avec espace insécable."""
    if value is None or value == "":
        return ""
    return f"{nombre(value)}{NBSP}%"


@register.filter
def signe_pct(value) -> str:
    """Variation signée : « +18 % », « −16 % », « 0 % »."""
    if value is None or value == "":
        return ""
    number = int(value)
    if number > 0:
        return f"+{number}{NBSP}%"
    if number < 0:
        return f"{MINUS}{abs(number)}{NBSP}%"
    return f"0{NBSP}%"


@register.filter
def jours(value) -> str:
    """« 1 jour », « 19 jours » (0 et 1 au singulier)."""
    if value is None or value == "":
        return ""
    number = int(value)
    return f"{number} jour" if abs(number) <= 1 else f"{number} jours"


@register.filter
def pluriel(value, forms: str = ",s") -> str:
    """Accord simple : {{ n|pluriel:"engagement,engagements" }} renvoie le mot accordé."""
    singular, _, plural = forms.partition(",")
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 0
    if "," not in forms:
        return forms if abs(number) <= 1 else forms + "s"
    return singular if abs(number) <= 1 else plural


@register.filter
def fcfa(value) -> str:
    """« 2 550 FCFA »."""
    if value is None or value == "":
        return ""
    return f"{nombre(value)}{NBSP}FCFA"


def quantity_with_unit(value, unit: str) -> str:
    """« 6,5 t », « 30 % », « 1 » : les symboles (t, kg, ha, %) suivent chaque nombre."""
    text = nombre(value)
    if unit in SYMBOL_UNITS:
        return f"{text}{NBSP}{unit}"
    return text


SYMBOL_UNITS = {"t", "kg", "ha", "%", "l", "L"}


@register.filter
def initiale_minuscule(value) -> str:
    """« Partenaire B » → « partenaire B » (dans une phrase), sans toucher au reste."""
    text = str(value or "")
    return text[:1].lower() + text[1:]


@register.filter
def identifiant(value) -> str:
    """L'identifiant d'un compte tel qu'on le lit : « 6 99 11 22 33 » pour un numéro du Cameroun."""
    from core import identifiers

    return identifiers.display(str(value or ""))
