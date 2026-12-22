"""Nombres, dates et accords dans la langue de la page.

Français : 42 %, 1 500, 6,5, 19 avril 2027, 1er mars, 19 jours, 8 h 12.
Anglais : 42%, 1,500, 6.5, 19 April 2027, 1 March, 19 days, 8:12.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template
from django.utils import translation
from django.utils.safestring import mark_safe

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
MONTHS_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
MONTHS_SHORT_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@register.simple_tag
def dp():
    """Deux-points après un libellé : « Région&nbsp;: » en français, « Region: » en anglais."""
    return mark_safe(":" if english() else "&nbsp;:")


@register.filter
def rang(value) -> str:
    """Rang ordinal : « 1<sup>re</sup> », « 2<sup>e</sup> » ; en anglais « 1st », « 2nd », « 3rd », « 11th »."""
    if value is None or value == "":
        return ""
    number = int(value)
    if english():
        suffix = "th" if 10 <= number % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
        return mark_safe(f"{number}{suffix}")
    return mark_safe(f"{number}<sup>{'re' if number == 1 else 'e'}</sup>")


@register.simple_tag
def textes_js():
    """Bloc JSON des textes du script traduits, pour une page anglaise ; rien pour une page française."""
    from core.language import js_texts

    texts = js_texts()
    if not texts:
        return ""
    data = json.dumps(texts, ensure_ascii=False, separators=(",", ":")).translate(_JSON_ESCAPES)
    return mark_safe(f'<script id="textes" type="application/json">{data}</script>')


_JSON_ESCAPES = {ord(">"): "\\u003E", ord("<"): "\\u003C", ord("&"): "\\u0026"}


@register.simple_tag
def pv():
    """Point-virgule entre deux éléments d'une liste : « A&nbsp;; B » en français, « A; B » en anglais."""
    return mark_safe(";" if english() else "&nbsp;;")


@register.simple_tag
def pc():
    """Signe pour cent après un nombre : « 42&nbsp;% » en français, « 42% » en anglais."""
    return mark_safe("%" if english() else "&nbsp;%")


def english() -> bool:
    return (translation.get_language() or "fr").startswith("en")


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
    if english():
        return str(day.day)
    return "1er" if day.day == 1 else str(day.day)


@register.filter
def date_fr(value, style: str = "") -> str:
    """« 19 avril 2027 » ; style « court » : « 1er mars » ; « long » : « lundi 19 avril 2027 »."""
    day = _as_date(value)
    if day is None:
        return ""
    months, weekdays = (MONTHS_EN, WEEKDAYS_EN) if english() else (MONTHS, WEEKDAYS)
    text = f"{_day_label(day)} {months[day.month - 1]}"
    if style == "court":
        return text
    text = f"{text} {day.year}"
    if style == "long":
        return f"{weekdays[day.weekday()]} {text}"
    return text


@register.filter
def mois_fr(value, style: str = "") -> str:
    """« avril 2027 » ; style « court » : « avr. » ; « seul » : « avril »."""
    day = _as_date(value)
    if day is None:
        return ""
    months, short = (MONTHS_EN, MONTHS_SHORT_EN) if english() else (MONTHS, MONTHS_SHORT)
    if style == "court":
        return short[day.month - 1]
    if style == "seul":
        return months[day.month - 1]
    return f"{months[day.month - 1]} {day.year}"


def month_name(number: int) -> str:
    """Le nom d'un mois (1 à 12) dans la langue de la page : « avril », « April »."""
    return (MONTHS_EN if english() else MONTHS)[number - 1]


@register.filter
def heure_fr(value) -> str:
    """« 8 h 12 », « 7 h 00 » ; en anglais « 8:12 »."""
    if not isinstance(value, datetime):
        return ""
    if value.tzinfo is not None:
        value = value.astimezone(DOUALA)
    if english():
        return f"{value.hour}:{value.minute:02d}"
    return f"{value.hour} h {value.minute:02d}"


@register.filter
def date_heure_fr(value, style: str = "") -> str:
    """« 19 avril 2027 à 8 h 12 » (style « court » : « 19 avril à 8 h 12 »)."""
    if not isinstance(value, datetime):
        return ""
    return f"{date_fr(value, style)} {'at' if english() else 'à'} {heure_fr(value)}"


def _group_thousands(digits: str) -> str:
    parts = []
    while len(digits) > 3:
        parts.insert(0, digits[-3:])
        digits = digits[:-3]
    parts.insert(0, digits)
    return ("," if english() else NBSP).join(parts)


@register.filter
def nombre(value, decimals=None) -> str:
    """« 1 500 », « 6,5 », « 10 » (zéros inutiles retirés) ; en anglais « 1,500 », « 6.5 »."""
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
        result += ("." if english() else ",") + fraction
    return result


@register.filter
def pct(value) -> str:
    """« 42 % » avec espace insécable ; en anglais « 42% »."""
    if value is None or value == "":
        return ""
    return f"{nombre(value)}{_percent()}"


@register.filter
def signe_pct(value) -> str:
    """Variation signée : « +18 % », « −16 % », « 0 % »."""
    if value is None or value == "":
        return ""
    number = int(value)
    if number > 0:
        return f"+{number}{_percent()}"
    if number < 0:
        return f"{MINUS}{abs(number)}{_percent()}"
    return f"0{_percent()}"


def _percent() -> str:
    return "%" if english() else f"{NBSP}%"


@register.filter
def jours(value) -> str:
    """« 1 jour », « 19 jours » (0 et 1 au singulier) ; en anglais « 1 day », « 0 days »."""
    if value is None or value == "":
        return ""
    number = int(value)
    if english():
        return f"{number} day" if abs(number) == 1 else f"{number} days"
    return f"{number} jour" if abs(number) <= 1 else f"{number} jours"


@register.filter
def pluriel(value, forms: str = ",s") -> str:
    """Accord simple : {{ n|pluriel:_("engagement,engagements") }} renvoie le mot accordé. En français, 0 et 1 sont
    au singulier ; en anglais, seul 1 l'est (« 0 commitments »)."""
    singular, _, plural = forms.partition(",")
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 0
    one = abs(number) == 1 if english() else abs(number) <= 1
    if "," not in forms:
        return forms if one else forms + "s"
    return singular if one else plural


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
