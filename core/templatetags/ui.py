"""Éléments d'interface : icônes Lucide en ligne, glyphes d'état, puces d'état."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from django import template
from django.conf import settings
from django.utils.html import escape, format_html
from django.utils.safestring import mark_safe
from django.utils.translation import gettext

from core import brand, programme

register = template.Library()

ICON_DIR = Path(settings.BASE_DIR) / "static" / "icons"
ICON_NAME = re.compile(r"[a-z0-9-]+")

# Glyphes d'état repris de design/maquettes.html (toujours accompagnés du mot).
GLYPHS = {
    "done": (
        '<circle cx="8" cy="8" r="7" fill="currentColor"/>'
        '<path d="M4.6 8.3l2.2 2.2 4.6-4.9" stroke="#fff" stroke-width="1.8" fill="none" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "prog": (
        '<circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/>'
        '<path d="M8 1.8a6.2 6.2 0 0 1 0 12.4z" fill="currentColor"/>'
    ),
    "late": (
        '<path d="M8 1.4l6.9 12.2H1.1z" fill="currentColor" stroke="currentColor" '
        'stroke-width="0.6" stroke-linejoin="round"/>'
        '<path d="M8 6v3.5" stroke="#fff" stroke-width="1.7" stroke-linecap="round"/>'
        '<circle cx="8" cy="11.5" r="1" fill="#fff"/>'
    ),
    "todo": (
        '<circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-dasharray="2.6 2"/>'
    ),
    "stop": (
        '<circle cx="8" cy="8" r="6.2" fill="none" stroke="currentColor" stroke-width="1.6"/>'
        '<path d="M4.3 11.7l7.4-7.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>'
    ),
    "info": (
        '<circle cx="8" cy="8" r="7" fill="currentColor"/>'
        '<path d="M8 7.2v4" stroke="#fff" stroke-width="1.7" stroke-linecap="round"/>'
        '<circle cx="8" cy="4.8" r="1" fill="#fff"/>'
    ),
}

CATEGORY_CLASS = {
    "realise": "done",
    "en_cours": "prog",
    "en_retard": "late",
    "pas_commence": "todo",
    "abandonne": "stop",
    # niveaux d'alerte
    "haute": "late",
    "moyenne": "prog",
    "information": "info",
}

DOMAIN_ICONS = {
    "pratiques": "domaine-pratiques",
    "gouvernance": "domaine-gouvernance",
    "volumes_qualite": "domaine-volumes-qualite",
    "femmes_jeunes": "domaine-femmes-jeunes",
    "nutrition": "domaine-nutrition",
}


@lru_cache(maxsize=256)
def _icon_source(name: str) -> str:
    if not ICON_NAME.fullmatch(name):
        return ""
    path = ICON_DIR / f"{name}.svg"
    if not path.exists():
        return ""
    svg = path.read_text(encoding="utf-8").strip()
    root, _, rest = svg.partition(">")
    return re.sub(r'\s(?:height|width)="\d+"', "", root) + ">" + rest


def icon_svg(name: str, css: str = "", label: str = "") -> str:
    """SVG de static/icons/<name>.svg, en ligne pour hériter de la couleur du texte."""
    source = _icon_source(name)
    if not source:
        return ""
    classes = "i" + (f" {css}" if css else "")
    attrs = f' class="{escape(classes)}"'
    if label:
        attrs += f' role="img" aria-label="{escape(label)}"'
    else:
        attrs += ' aria-hidden="true" focusable="false"'
    return mark_safe(source.replace("<svg", "<svg" + attrs, 1))


def glyph_svg(category: str, css: str = "") -> str:
    kind = CATEGORY_CLASS.get(category, category)
    body = GLYPHS.get(kind, GLYPHS["todo"])
    classes = "g" + (f" {css}" if css else "")
    return mark_safe(
        f'<svg class="{escape(classes)}" viewBox="0 0 16 16" aria-hidden="true" focusable="false">{body}</svg>'
    )


@register.simple_tag(takes_context=True)
def envoi_unique(context):
    """Champs cachés d'un formulaire qui enregistre (`core/once.py`) : « envoi », le numéro qui fait qu'un envoi
    n'est enregistré qu'une fois, et « envoi_compte », le compte qui l'a rempli (un envoi gardé sans réseau ne
    part que pour ce compte, static/js/sw.js)."""
    from core.once import FIELD, new_key

    request = context.get("request")
    account = request.user.pk if request is not None and request.user.is_authenticated else ""
    return format_html('<input type="hidden" name="{}" value="{}"><input type="hidden" name="envoi_compte" value="{}">',
                       FIELD, new_key(), account)


@register.simple_tag
def icon(name, css="", label=""):
    return icon_svg(str(name), str(css), str(label))


@register.simple_tag
def glyph(category, css=""):
    return glyph_svg(str(category), str(css))


@register.simple_tag
def state_chip(category, text, big=False):
    """Puce d'état : glyphe et mot (jamais la couleur seule)."""
    kind = CATEGORY_CLASS.get(str(category), "todo")
    return format_html(
        '<span class="st {}{}">{}<span>{}</span></span>',
        kind,
        " big" if big else "",
        glyph_svg(str(category)),
        text,
    )


@register.filter
def state_class(category) -> str:
    return CATEGORY_CLASS.get(str(category), "todo")


@register.simple_tag
def domain_icon(domain, css=""):
    return icon_svg(DOMAIN_ICONS.get(str(domain), "plans"), str(css))


@register.filter
def region(name):
    """Le nom d'une région dans la langue de la page (« Extrême-Nord », « Far North »)."""
    return programme.region_name(name)


@register.filter
def get_item(mapping, key):
    """Valeur d'un dictionnaire dans un gabarit : {{ row.counts|get_item:"realise" }}."""
    try:
        return mapping.get(key)
    except AttributeError:
        return None


# --- Les parcelles : le motif des engagements, en décor de la page de connexion ---------------------------------
# Une case par engagement : pleine quand c'est réalisé, claire quand c'est en cours, vide quand rien n'a commencé.
PARCEL_CELL, PARCEL_GAP = 8, 2


def _parcels(states, columns: int) -> str:
    step = PARCEL_CELL + PARCEL_GAP
    parts = []
    for index, state in enumerate(states):
        x, y = (index % columns) * step, (index // columns) * step
        if state == "empty":
            parts.append(f'<rect x="{x + .75}" y="{y + .75}" width="{PARCEL_CELL - 1.5}" height="{PARCEL_CELL - 1.5}" '
                         'rx="1" fill="none" stroke="currentColor" stroke-width="1.5"/>')
        else:
            opacity = ' fill-opacity=".45"' if state == "half" else ""
            parts.append(f'<rect x="{x}" y="{y}" width="{PARCEL_CELL}" height="{PARCEL_CELL}" rx="1.5" '
                         f'fill="currentColor"{opacity}/>')
    return "".join(parts)


def _parcel_svg(states, columns: int, css: str) -> str:
    rows = -(-len(states) // columns)
    width = columns * (PARCEL_CELL + PARCEL_GAP) - PARCEL_GAP
    height = rows * (PARCEL_CELL + PARCEL_GAP) - PARCEL_GAP
    return mark_safe(f'<svg class="{escape(css)}" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
                     f'aria-hidden="true" focusable="false">{_parcels(states, columns)}</svg>')


@register.simple_tag
def brand_slogan():
    return gettext(brand.SLOGAN)


@register.simple_tag
def programme_regions():
    """« Extrême-Nord, Adamaoua et Est » : les régions de mise en œuvre, dans l'ordre du programme."""
    names = [programme.region_name(name) for name in programme.PROJECT_REGIONS]
    return gettext("%(names)s et %(last)s") % {"names": ", ".join(names[:-1]), "last": names[-1]}


@register.inclusion_tag("core/_numero_vert.html")
def feedback_line():
    """Le numéro vert pour les plaintes et les suggestions : page de connexion et page « Plus » des coopératives."""
    return {"number": programme.FEEDBACK_LINE}


@register.inclusion_tag("core/_partenaires.html")
def partners_band():
    """Le bandeau des partenaires de la page de connexion (`core/programme.py`)."""
    return {"groups": programme.groups()}


@register.simple_tag
def brand_mark(css="brand-mark"):
    """Le logo ConvergeFood : cinq cercles blancs autour d'un point, sur le carré bleu (`core/brand.py`)."""
    return brand.svg(str(css))


@register.simple_tag
def parcel_field(columns=14, rows=4, css="parcel-field"):
    """Un champ de parcelles pour la page de connexion : le motif des engagements, en plus grand."""
    states = []
    for index in range(int(columns) * int(rows)):
        value = (index * 37 + (index // int(columns)) * 11) % 10
        states.append("full" if value < 5 else "half" if value < 8 else "empty")
    return _parcel_svg(states, int(columns), str(css))

