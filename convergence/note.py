"""La note de situation (Word) : l'essentiel du programme sur deux pages, calculé au moment du téléchargement."""
from __future__ import annotations

from django.conf import settings

from convergence.services import Convergence
from core import dates
from core.coverage import STATE_LABELS
from core.modules import counted
from core.templatetags.fr import date_fr, nombre
from core.word import bullets, heading, new_document, para, table, to_bytes
from plans.services import DashboardData

PAGE_CM = 17.0


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def filename() -> str:
    return f"note-de-situation-{dates.today().isoformat()}.docx"


def _essentials(view: Convergence, plans: DashboardData | None) -> list:
    items = [view.headline]
    if plans is not None and plans.engagements:
        late = plans.by_category.get("en_retard", 0)
        items.append(
            f"Plans d'engagement : {plans.progress_pct} % des {plans.engagements} engagements réalisés ; "
            f"{counted(late, '1 engagement en retard', 'engagements en retard')} dans "
            f"{counted(plans.late_coops, '1 coopérative', 'coopératives')}.")
    members = sum(region.members for region in view.regions)
    women = sum(region.women for region in view.regions)
    if members:
        items.append(f"{nombre(members)} membres, dont {round(100 * women / members)} % de femmes.")
    for total in view.totals:
        items.append(f"{total.label} : en place dans {total.active} coopératives sur {total.total}.")
    return items


def build_note(view: Convergence, plans: DashboardData | None) -> bytes:
    today = dates.today()
    subtitle = f"Programme ConvergeFood, situation au {date_fr(today)}."
    if settings.DEMO_MODE:
        subtitle += " Données fictives de démonstration."
    document = new_document("Note de situation", subtitle,
                            f"ConvergeFood. Note produite par l'application le {date_fr(today)}, "
                            "à partir des données du moment.")
    heading(document, "L'essentiel")
    bullets(document, _essentials(view, plans))

    heading(document, "Par région")
    table(document, ["Région", "Sous-bureau du PAM", "Coopératives", "Toutes les interventions", "Membres", "Femmes"],
          [(region.name, region.office or "—", len(region.rows), region.complete if region.rows else "—",
            nombre(region.members) if region.rows else "—",
            f"{region.women_pct} %" if region.rows else "—") for region in view.regions],
          [3.2, 3.2, 2.4, 3.4, 2.4, 2.4])

    heading(document, "Interventions")
    table(document, ["Intervention", "En place", "À suivre", "Absente"],
          [(total.label, total.active, total.watch, total.missing) for total in view.totals],
          [7.4, 3.2, 3.2, 3.2])

    priorities = view.priorities
    if priorities:
        heading(document, "Où agir d'abord")
        bullets(document, [
            (f"{row.cooperative.name} ({row.cooperative.region}) : ",
             " ; ".join(f"{_lower_first(gap.column)}, {_lower_first(gap.cell.text or gap.cell.label)}"
                        for gap in row.gaps) + ".")
            for row in priorities])

    heading(document, "Coopérative par coopérative")
    labels = [column.label for column in view.columns]
    first, rest = 3.6, (PAGE_CM - 3.6 - 2.6) / max(len(labels), 1)
    table(document, ["Coopérative", "Région", *labels],
          [(row.cooperative.name, row.cooperative.region, *(STATE_LABELS[cell.state] for cell in row.cells))
           for row in view.rows],
          [first, 2.6, *([rest] * len(labels))], font_size=8.5)
    para(document, "En place : l'intervention fonctionne. À suivre : elle existe mais demande une action. "
                   "Absente : elle n'a pas encore commencé.")
    return to_bytes(document)
