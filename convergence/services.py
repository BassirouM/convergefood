"""La vue « Convergence » : les interventions du programme qui se rejoignent sur chaque coopérative.

Les colonnes viennent des modules actifs (point d'extension `coverage`, voir `core/coverage.py`) : couper un module
retire sa colonne, en ajouter un ajoute la sienne.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.utils.html import escape
from django.utils.safestring import SafeString
from django.utils.translation import gettext

from core import modules
from core.charts import TRACK, UN, _fit, _n, _svg
from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from core.modules import counted
from core.programme import region_name
from core.text_db import french_order
from plans.constants import PROJECT_REGIONS
from plans.models import Cooperative

PRIORITIES_SHOWN = 6
WATCH_COLOR = "#D99A1E"


@dataclass(frozen=True)
class Gap:
    column: str
    cell: Cell


@dataclass(frozen=True)
class Row:
    cooperative: Cooperative
    cells: tuple[Cell, ...]
    labels: tuple[str, ...]

    def _count(self, state: str) -> int:
        return sum(1 for cell in self.cells if cell.state == state)

    @property
    def active(self) -> int:
        return self._count(ACTIVE)

    @property
    def missing(self) -> int:
        return self._count(MISSING)

    @property
    def watch(self) -> int:
        return self._count(WATCH)

    @property
    def complete(self) -> bool:
        return bool(self.cells) and self.active == len(self.cells)

    @property
    def entries(self) -> list[Gap]:
        """Chaque case avec le nom de sa colonne."""
        return [Gap(label, cell) for label, cell in zip(self.labels, self.cells)]

    @property
    def gaps(self) -> list[Gap]:
        return [entry for entry in self.entries if entry.cell.state != ACTIVE]


@dataclass(frozen=True)
class ColumnTotal:
    label: str
    active: int
    watch: int
    missing: int

    @property
    def total(self) -> int:
        return self.active + self.watch + self.missing


@dataclass(frozen=True)
class Region:
    """Une région du projet, même sans coopérative suivie pour l'instant."""

    name: str
    office: str
    rows: list[Row]

    @property
    def label(self) -> str:
        """Le nom de la région dans la langue de la page."""
        return region_name(self.name)

    @property
    def complete(self) -> int:
        return sum(1 for row in self.rows if row.complete)

    @property
    def members(self) -> int:
        return sum(row.cooperative.members for row in self.rows)

    @property
    def women(self) -> int:
        return sum(row.cooperative.women_members for row in self.rows)

    @property
    def women_pct(self) -> int:
        return round(100 * self.women / self.members) if self.members else 0


@dataclass(frozen=True)
class Convergence:
    columns: list[Coverage]
    regions: list[Region]
    totals: list[ColumnTotal]

    @property
    def rows(self) -> list[Row]:
        return [row for region in self.regions for row in region.rows]

    @property
    def total(self) -> int:
        return len(self.rows)

    @property
    def complete(self) -> int:
        return sum(1 for row in self.rows if row.complete)

    @property
    def headline(self) -> str:
        """« 5 coopératives sur 16 reçoivent toutes les interventions suivies. »"""
        if not self.total or not self.columns:
            return gettext("Aucune coopérative ni intervention à montrer pour l'instant.")
        if self.complete == 1:
            return gettext("1 coopérative sur %(total)s reçoit toutes les interventions suivies.") % {
                "total": self.total}
        return gettext("%(done)s coopératives sur %(total)s reçoivent toutes les interventions suivies.") % {
            "done": self.complete, "total": self.total}

    @property
    def headline_label(self) -> str:
        """Ce qui suit le grand nombre « 10 sur 16 »."""
        if self.complete == 1:
            return gettext("coopérative reçoit toutes les interventions suivies")
        return gettext("coopératives reçoivent toutes les interventions suivies")

    @property
    def priorities(self) -> list[Row]:
        """Les coopératives où il manque le plus d'interventions : absentes d'abord, puis à suivre."""
        waiting = [row for row in self.rows if not row.complete]
        waiting.sort(key=lambda row: (-row.missing, -row.watch, row.cooperative.name))
        return waiting[:PRIORITIES_SHOWN]


def columns_for(cooperatives) -> list[Coverage]:
    found = [column for column in modules.run_hooks("coverage", cooperatives) if column is not None]
    return sorted(found, key=lambda column: (column.order, column.label))


def build(cooperatives) -> Convergence:
    coops = list(cooperatives.select_related("reference_market", "partner").order_by(*french_order("name")))
    columns = columns_for(coops)
    labels = tuple(column.label for column in columns)
    rows = [Row(coop, tuple(column.cell(coop) for column in columns), labels) for coop in coops]
    names = list(PROJECT_REGIONS) + sorted({coop.region for coop in coops} - set(PROJECT_REGIONS))
    regions = [Region(name, PROJECT_REGIONS.get(name, ""), [row for row in rows if row.cooperative.region == name])
               for name in names]
    totals = []
    for index, column in enumerate(columns):
        states = [row.cells[index].state for row in rows]
        totals.append(ColumnTotal(column.label, states.count(ACTIVE), states.count(WATCH), states.count(MISSING)))
    return Convergence(columns, regions, totals)


def coverage_chart(totals: list[ColumnTotal], uid: str = "g-convergence") -> SafeString:
    """Une barre par intervention, à l'échelle du nombre de coopératives : en place (bleu), à suivre (ambre),
    absente (piste vide). Le nom au-dessus de la barre, le nombre en place à droite : lisible sur un téléphone."""
    top, pitch, width, bar = 2, 46, 340, 14
    parts = []
    for index, total in enumerate(totals):
        y = top + index * pitch
        scale = width / (total.total or 1)
        active_w, watch_w = total.active * scale, total.watch * scale
        summary = gettext("%(label)s : %(active)s, %(watch)s, %(missing)s") % {
            "label": total.label,
            "active": counted(total.active, gettext("1 en place"), gettext("en place")),
            "watch": counted(total.watch, gettext("1 à suivre"), gettext("à suivre")),
            "missing": counted(total.missing, gettext("1 absente"), gettext("absentes"))}
        out_of = gettext("%(done)s sur %(total)s") % {"done": total.active, "total": total.total}
        parts.append(
            f"<g><title>{escape(summary)}</title>"
            f'<text x="0" y="{y + 13}" class="ct2">{escape(_fit(total.label, 30))}</text>'
            f'<text x="{width}" y="{y + 13}" text-anchor="end" class="cv2">{escape(out_of)}</text>'
            f'<rect x="0" y="{y + 20}" width="{width}" height="{bar}" rx="3" fill="{TRACK}"/>'
            f'<rect x="0" y="{y + 20}" width="{_n(active_w)}" height="{bar}" rx="3" fill="{UN}"/>'
            f'<rect x="{_n(active_w)}" y="{y + 20}" width="{_n(watch_w)}" height="{bar}" fill="{WATCH_COLOR}"/></g>'
        )
    desc = gettext("Coopératives où chaque intervention est en place : %(values)s.") % {
        "values": "; ".join(gettext("%(label)s, %(done)s sur %(total)s") % {
            "label": total.label, "done": total.active, "total": total.total} for total in totals)}
    height = max(top + pitch * len(totals) - 10, 30)
    return _svg(uid, width, height, gettext("Interventions en place"), desc, "".join(parts))
