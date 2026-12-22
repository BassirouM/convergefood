"""Graphiques SVG produits côté serveur, sans bibliothèque JavaScript.

Chaque fonction renvoie un SVG prêt à insérer : textes échappés, titre et description accessibles,
une infobulle par point ou par barre. La page ajoute « Voir les données » (un petit tableau) sous la courbe.
Couleurs : bleu des Nations unies ; latérite sous 25 % (seuil repris par le tableau de bord).
"""
from __future__ import annotations

from dataclasses import dataclass

from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import gettext

from core.templatetags.fr import mois_fr, nombre
from core.templatetags.fr import pct as pct_text

UN = "#009EDB"
TRACK = "#E9EEEA"
GRID = "#E3E8E4"
LOW_PCT = 25


def _n(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _fit(label: str, limit: int) -> str:
    return label if len(label) <= limit else label[: limit - 1] + "…"


def _svg(uid: str, width: int, height: int, title: str, desc: str, body: str) -> SafeString:
    return mark_safe(
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" class="chart" role="img" '
        f'aria-labelledby="{uid}-t {uid}-d" xmlns="http://www.w3.org/2000/svg">'
        f'<title id="{uid}-t">{escape(title)}</title><desc id="{uid}-d">{escape(desc)}</desc>{body}</svg>'
    )


@dataclass(frozen=True)
class CountBar:
    label: str
    value: int
    text: str  # écrit au bout de la barre, ex. « 10 séances, 203 participants »
    url: str = ""


def count_bars(rows: list[CountBar], title: str, desc: str, uid: str = "g-nombres") -> SafeString:
    """Barres horizontales de nombres : axe à zéro, la plus grande valeur occupe toute la piste,
    le nombre est écrit au bout de chaque barre ; une barre peut mener à la page filtrée."""
    top, pitch, label_x, track_x, track_w = 4, 34, 132, 142, 236
    biggest = max((row.value for row in rows), default=0) or 1
    parts = []
    for index, row in enumerate(rows):
        y = top + index * pitch
        width = track_w * max(row.value, 0) / biggest
        inner = (
            f"<title>{escape(row.label)} : {escape(row.text)}</title>"
            f'<text x="{label_x}" y="{y + 13}" text-anchor="end" class="ct">{escape(_fit(row.label, 20))}</text>'
            f'<rect x="{track_x}" y="{y}" width="{_n(max(width, 2))}" height="18" rx="3" fill="{UN}"/>'
            f'<text x="{_n(track_x + width + 8)}" y="{y + 13}" class="cv">{escape(row.text)}</text>'
        )
        parts.append(f'<a href="{escape(row.url)}">{inner}</a>' if row.url else f"<g>{inner}</g>")
    return _svg(uid, track_x + track_w + 200, max(top + pitch * len(rows) - 8, 30), title, desc, "".join(parts))


def line_chart(points: list[tuple], uid: str = "g-evolution") -> SafeString:
    """Courbe de l'avancement en fin de mois : [(premier jour du mois, pourcentage), …]."""
    left, right, base_y, span = 40, 300, 140, 120
    top_value = 50 if all(value <= 50 for _month, value in points) else 100
    scale = span / top_value
    body = []
    for level in range(0, top_value + 1, 25):
        y = base_y - level * scale
        body.append(f'<line x1="34" y1="{_n(y)}" x2="310" y2="{_n(y)}" stroke="{GRID}"/>')
        body.append(f'<text x="28" y="{_n(y + 4)}" text-anchor="end" class="cm">{escape(pct_text(level))}</text>')
    if points:
        step = (right - left) / (len(points) - 1) if len(points) > 1 else 0
        coords = [((left + index * step) if len(points) > 1 else (left + right) / 2, base_y - value * scale)
                  for index, (_month, value) in enumerate(points)]
        line = " L".join(f"{_n(x)},{_n(y)}" for x, y in coords)
        body.append(f'<path d="M{line} L{_n(coords[-1][0])},{base_y} L{_n(coords[0][0])},{base_y} Z" fill="{UN}" opacity="0.10"/>')
        body.append(f'<path d="M{line}" fill="none" stroke="{UN}" stroke-width="2.6" stroke-linejoin="round"/>')
        for (month, value), (x, y) in zip(points, coords):
            body.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="4.5" fill="#fff" stroke="{UN}" stroke-width="2.4">'
                        f"<title>{escape(gettext('%(label)s : %(value)s') % {'label': mois_fr(month), 'value': pct_text(value)})}</title></circle>")
            body.append(f'<text x="{_n(x)}" y="{_n(y - 11)}" text-anchor="middle" class="cv">{escape(pct_text(value))}</text>')
            body.append(f'<text x="{_n(x)}" y="160" text-anchor="middle" class="ct">{escape(mois_fr(month, "court"))}</text>')
    desc = gettext("Part des engagements réalisés en fin de mois : %(values)s.") % {
        "values": ", ".join(f"{mois_fr(month)} {pct_text(value)}" for month, value in points)}
    return _svg(uid, 330, 172, gettext("Évolution de l'avancement"), desc, "".join(body))


# --- Prix : une courbe par marché, un marché mis en avant ------------------------------------------------

MUTED_LINE = "#A7B2AC"
UN_DEEP = "#0B4A6E"
NICE_STEPS = (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000)
LABEL_GAP = 15


def _nice_range(low: int, high: int, ticks: int = 5) -> tuple[int, int, int]:
    """Bornes rondes de l'axe des prix (au plus `ticks` intervalles) ; l'axe ne part pas de zéro."""
    for step in NICE_STEPS:
        bottom, top = (low // step) * step, -(-high // step) * step
        if top == bottom:
            top = bottom + step
        if (top - bottom) // step <= ticks:
            return bottom, top, step
    return bottom, top, step


def _spread(positions: list[float], low: float, high: float) -> list[float]:
    """Écarte les étiquettes de fin de courbe pour qu'elles ne se chevauchent pas."""
    order = sorted(range(len(positions)), key=lambda index: positions[index])
    placed = [0.0] * len(positions)
    cursor = low
    for index in order:
        cursor = max(positions[index], cursor)
        placed[index] = cursor
        cursor += LABEL_GAP
    overflow = cursor - LABEL_GAP - high
    if overflow > 0:
        placed = [value - overflow for value in placed]
    return placed


def price_lines(weeks: list, series: list[tuple[str, tuple]], highlight: int, unit: str, title: str,
                uid: str = "g-prix") -> SafeString:
    """Prix d'un produit sur plusieurs semaines : une ligne par marché, celle du marché choisi en bleu,
    les autres en gris ; étiquette (marché et dernier prix) au bout de chaque ligne."""
    from core.templatetags.fr import date_fr

    values = [value for _label, prices in series for value in prices if value is not None]
    if not weeks or not values:
        return mark_safe("")
    left, right, top, bottom = 52, 448, 16, 236
    low, high, step = _nice_range(min(values), max(values))
    span = len(weeks) - 1 or 1

    def x(index: int) -> float:
        return left + index * (right - left) / span

    def y(value: int) -> float:
        return bottom - (value - low) * (bottom - top) / (high - low)

    body = []
    for level in range(low, high + 1, step):
        body.append(f'<line x1="{left - 6}" y1="{_n(y(level))}" x2="{right}" y2="{_n(y(level))}" stroke="{GRID}"/>')
        body.append(f'<text x="{left - 10}" y="{_n(y(level) + 4)}" text-anchor="end" class="cm">{escape(nombre(level))}</text>')
    for index, week in enumerate(weeks):
        if (len(weeks) - 1 - index) % 2 == 0:
            label = f"{date_fr(week, 'court').split()[0]} {mois_fr(week, 'court')}"
            body.append(f'<text x="{_n(x(index))}" y="{bottom + 22}" text-anchor="middle" class="cm">{escape(label)}</text>')
    order = [index for index in range(len(series)) if index != highlight] + [highlight]
    ends = []
    for index in order:
        label, prices = series[index]
        strong = index == highlight
        path, pen_down = [], False
        for position, value in enumerate(prices):
            if value is None:
                pen_down = False
                continue
            path.append(f"{'L' if pen_down else 'M'}{_n(x(position))},{_n(y(value))}")
            pen_down = True
        color, width = (UN, "3") if strong else (MUTED_LINE, "1.6")
        body.append(f'<path d="{" ".join(path)}" fill="none" stroke="{color}" stroke-width="{width}" '
                    f'stroke-linejoin="round" stroke-linecap="round"/>')
        if strong:
            for position, value in enumerate(prices):
                if value is not None:
                    tip = gettext("%(label)s, semaine du %(week)s : %(price)s") % {
                        "label": label, "week": date_fr(weeks[position]), "price": f"{nombre(value)} {unit}"}
                    body.append(f'<circle cx="{_n(x(position))}" cy="{_n(y(value))}" r="3.6" fill="#fff" stroke="{UN}" '
                                f'stroke-width="2.2"><title>{escape(tip)}</title></circle>')
        last = next(((position, value) for position, value in reversed(list(enumerate(prices))) if value is not None), None)
        if last is not None:
            ends.append((index, label, last[1], y(last[1])))
    placed = _spread([end[3] for end in ends], top, bottom)
    for (index, label, value, _y), label_y in zip(ends, placed):
        css = ' class="ct" font-weight="700" fill="' + UN_DEEP + '"' if index == highlight else ' class="cm"'
        body.append(f'<text x="{right + 10}" y="{_n(label_y + 4)}"{css}>{escape(label)} {escape(nombre(value))}</text>')
    desc = gettext("%(title)s. Semaine du %(week)s : %(prices)s.") % {
        "title": title, "week": date_fr(weeks[-1]),
        "prices": ", ".join(f"{label} {nombre(value)} {unit}" for _index, label, value, _y in sorted(ends))}
    return _svg(uid, 560, 266, title, desc, "".join(body))

