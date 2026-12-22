"""Tableau de bord et liste des engagements en retard, avec filtres et exports Excel."""
from __future__ import annotations

from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.charts import LOW_PCT, line_chart
from core.exports import add_sheet, new_workbook, workbook_response, xlsx_response
from core.filters import DASHBOARD_KEYS, CoopFilters
from core.permissions import allowed
from core.templatetags.fr import NBSP, date_fr, jours, nombre
from core.templatetags.fr import pct as pct_text
from core.templatetags.ui import CATEGORY_CLASS
from kobo.models import SyncRun
from plans.constants import (CATEGORIES, CATEGORY_PLURALS, DOMAINS, NEAR_DUE_DAYS, PROJECT_REGIONS, SECTORS,
                             STATES)
from plans.display import PLOT_ORDER, plot_fill
from plans.services import DROPPED, ONGOING, commitments_of, dashboard_data, statuses_for

STATE_ORDER = ("realise", "en_cours", "en_retard", "pas_commence", "abandonne")
LATE_HEADERS = [gettext_lazy("Coopérative"), gettext_lazy("Commune"), gettext_lazy("Code"),
                gettext_lazy("Engagement"), gettext_lazy("Domaine"), gettext_lazy("Échéance"),
                gettext_lazy("Jours de retard")]


def url_or_empty(name: str, *args) -> str:
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ""


def _late_xlsx_rows(rows) -> list[list]:
    return [[row.cooperative.name, row.cooperative.commune, row.commitment.code, row.commitment.text,
             DOMAINS.get(row.commitment.domain, row.commitment.domain), row.commitment.due_date, row.status.days_late]
            for row in rows]


def _state_word(key: str, count: int) -> str:
    return (CATEGORIES[key] if count == 1 else CATEGORY_PLURALS[key]).lower()


def _states_text(counts: dict, keys=STATE_ORDER) -> str:
    """« 54 réalisés, 52 en cours, 6 en retard, 16 pas commencés » (abandonnés seulement s'il y en a)."""
    return ", ".join(f"{counts.get(key, 0)} {_state_word(key, counts.get(key, 0))}" for key in keys
                     if counts.get(key, 0) or key != DROPPED)


def _state_parts(data) -> list[dict]:
    """La barre des états : une part par état, de largeur proportionnelle au nombre d'engagements."""
    total = data.engagements
    return [
        {"key": key, "css": CATEGORY_CLASS.get(key, "todo"), "label": _state_word(key, count), "count": count,
         "width": f"{100 * count / total:.2f}" if total else "0"}
        for key in STATE_ORDER
        for count in [data.by_category.get(key, 0)]
        if count or key != DROPPED
    ]


def _cells(row) -> list[tuple[str, int]]:
    """Une case par engagement : réalisés, en cours (les plus avancés d'abord), en retard, pas commencés."""
    cells = [(status.category, plot_fill(commitment, status) if status.category == ONGOING else 0)
             for commitment, status in row.items]
    cells.sort(key=lambda cell: (PLOT_ORDER.index(cell[0]), -cell[1]))
    return [(CATEGORY_CLASS.get(category, "todo"), fill) for category, fill in cells]


def _field_rows(data, visible: set) -> list[dict]:
    """Avancement par coopérative : les coopératives n'ont pas toutes le même nombre d'engagements, chaque ligne
    montre donc ses cases et « réalisés sur engagements » à côté du pourcentage."""
    return [
        {"code": row.cooperative.code, "name": row.cooperative.name, "commune": row.cooperative.commune,
         "url": url_or_empty("plans:plan", row.cooperative.code) if row.cooperative.pk in visible else "",
         "done": row.done, "total": row.total, "pct": row.pct, "low": row.total > 0 and row.pct < LOW_PCT,
         "cells": _cells(row), "states": _states_text(row.counts)}
        for row in data.by_coop
    ]


def _names(names) -> str:
    """« Avenir, Entente et Espoir » : chaque nom une fois, dans l'ordre donné."""
    names = list(dict.fromkeys(names))
    if len(names) <= 1:
        return "".join(names)
    return gettext("%(names)s et %(last)s") % {"names": ", ".join(names[:-1]), "last": names[-1]}


def _evolution_note(points) -> str:
    """« 42 % au 19 avril, contre 27 % au 31 mars. »"""
    if len(points) < 2:
        return ""
    last, before = points[-1], points[-2]
    return gettext("%(pct)s au %(date)s, contre %(before)s au %(before_date)s.") % {
        "pct": pct_text(last.pct), "date": date_fr(last.at, "court"), "before": pct_text(before.pct),
        "before_date": date_fr(before.at, "court")}


def _weight_note(field_rows) -> str:
    """Le pourcentage compte chaque engagement une fois ; on le dit, avec l'écart réel entre les plans."""
    sizes = [row["total"] for row in field_rows if row["total"]]
    note = gettext("Chaque engagement compte une fois.")
    if sizes and min(sizes) != max(sizes):
        note += gettext(" Les coopératives en ont de %(fewest)s à %(most)s\u00a0: celle qui en a le plus pèse le plus "
                        "dans ce pourcentage.") % {"fewest": min(sizes), "most": max(sizes)}
    return note


def _watch(data) -> dict:
    """« À surveiller » : retards, coopératives sans visite, échéances proches, avec les noms."""
    return {
        "late_names": _names(row.cooperative.name for row in data.late_rows),
        "no_visit_names": ", ".join(
            f"{row.cooperative.name} ({jours(row.days) if row.days is not None else gettext('aucune visite')})"
            for row in data.no_visit_rows),
        "near_count": len(data.near_rows),
        "near_names": _names(row.cooperative.name for row in data.near_rows),
        "near_until": data.at + timedelta(days=NEAR_DUE_DAYS),
    }


def _no_visit_note(data) -> str:
    late_ids = {row.cooperative.pk for row in data.late_rows}
    total = len(data.no_visit_rows)
    both = sum(1 for row in data.no_visit_rows if row.cooperative.pk in late_ids)
    if not both:
        return ""
    if total == 1:
        return gettext("Cette coopérative a aussi des engagements en retard.")
    if both == total:
        if total == 2:
            return gettext("Ces deux coopératives ont aussi des engagements en retard.")
        return gettext("Ces %(count)s coopératives ont aussi des engagements en retard.") % {"count": total}
    return gettext("%(count)s de ces coopératives ont aussi des engagements en retard.") % {"count": both}


def _last_sync():
    return SyncRun.objects.filter(form="suivi", failed=False).order_by("-started_at").first()


def _export_dashboard(data, filters) -> object:
    """Données filtrées du tableau de bord : une feuille par bloc de la page."""
    workbook = new_workbook()
    counts = data.by_category
    add_sheet(workbook, gettext("Synthèse"), [gettext("Indicateur"), gettext("Valeur")], [
        [gettext("Situation au"), data.at],
        [gettext("Filtres"), filters.describe()],
        [gettext("Coopératives"), data.coops_total],
        [gettext("Plans chargés"), data.plans_loaded],
        [gettext("Engagements"), data.engagements],
        *[[CATEGORY_PLURALS[key], counts.get(key, 0)] for key in STATE_ORDER],
        [gettext("Engagements réalisés (%)"), data.progress_pct],
        [gettext("Coopératives avec un retard"), data.late_coops],
        [gettext("Coopératives sans visite depuis plus de 30 jours"), len(data.no_visit_rows)],
        [gettext("Membres"), data.members],
        [gettext("dont femmes"), data.women_members],
        [gettext("Part des femmes (%)"), data.women_pct],
    ], widths={1: 48, 2: 40})
    add_sheet(workbook, gettext("Coopératives"), [
        gettext("Code"), gettext("Coopérative"), gettext("Commune"), gettext("Département"), gettext("Filière"),
        gettext("Partenaire"), gettext("Membres"), gettext("dont femmes"), gettext("Engagements"), gettext("Réalisés"),
        gettext("En cours"), gettext("En retard"), gettext("Pas commencés"), gettext("Avancement (%)"),
        gettext("Dernière visite"),
    ], [[row.cooperative.code, row.cooperative.name, row.cooperative.commune, row.cooperative.department,
         SECTORS.get(row.cooperative.sector, row.cooperative.sector),
         row.cooperative.partner.name if row.cooperative.partner_id else "",
         row.cooperative.members, row.cooperative.women_members, row.total, row.done,
         row.counts.get("en_cours", 0), row.counts.get("en_retard", 0), row.counts.get("pas_commence", 0),
         row.pct, row.last_visit] for row in data.by_coop])
    items = list(commitments_of(filters.cooperatives, filters.domain).select_related("plan__cooperative"))
    statuses = statuses_for(items, data.at)
    add_sheet(workbook, gettext("Engagements"), [
        gettext("Code"), gettext("Coopérative"), gettext("Domaine"), gettext("Engagement"), gettext("Responsable"),
        gettext("Échéance"), gettext("Situation"), gettext("Dernier état déclaré"),
        gettext("Valeur atteinte"), gettext("Cible"), gettext("Unité"), gettext("Dernière visite"),
    ], [[item.code, item.plan.cooperative.name, DOMAINS.get(item.domain, item.domain), item.text, item.owner_role,
         item.due_date, CATEGORIES[statuses[item.pk].category], STATES.get(statuses[item.pk].state, ""),
         statuses[item.pk].value, item.target, item.unit, statuses[item.pk].last_visit] for item in items])
    add_sheet(workbook, gettext("Retards"), LATE_HEADERS, _late_xlsx_rows(data.late_rows))
    add_sheet(workbook, gettext("Domaines"), [gettext("Domaine"), gettext("Engagements"), gettext("Réalisés"),
                                         gettext("Avancement (%)")],
              [[row.label, row.total, row.done, row.pct] for row in data.by_domain])
    add_sheet(workbook, gettext("Évolution"), [gettext("Fin du mois"), gettext("Réalisés"),
                                           gettext("Engagements"), gettext("Avancement (%)")],
              [[point.at, point.done, point.total, point.pct] for point in data.monthly])
    return workbook_response(workbook, f"tableau_de_bord_{data.at:%Y-%m-%d}.xlsx")


@allowed(perms.can_view_dashboard)
def dashboard(request):
    user = request.user
    filters = CoopFilters.from_request(request, perms.dashboard_cooperatives(user), DASHBOARD_KEYS)
    data = dashboard_data(filters.cooperatives, at=filters.at, domain=filters.domain)
    can_export = perms.can_view_late_list(user)
    if request.GET.get("format") == "xlsx":
        if not can_export:
            raise PermissionDenied(gettext("Export réservé aux profils qui voient la liste des retards."))
        return _export_dashboard(data, filters)
    visible = set(perms.scope_cooperatives(user).values_list("pk", flat=True))
    region = filters.values.get("region")
    empty_region = ({"name": region, "office": PROJECT_REGIONS[region]}
                    if region in PROJECT_REGIONS and data.coops_total == 0 else None)
    field_rows = _field_rows(data, visible)
    return render(request, "plans/tableau_de_bord.html", {
        "filters": filters,
        "data": data,
        "empty": data.coops_total == 0 or data.engagements == 0,
        "empty_region": empty_region,
        "is_today": filters.at == dates.today(),
        "state_parts": _state_parts(data),
        "states_text": gettext("%(count)s engagements\u00a0: %(states)s.") % {
            "count": nombre(data.engagements), "states": _states_text(data.by_category)},
        "field_rows": field_rows,
        "any_plan_link": any(row["url"] for row in field_rows),
        "weight_note": _weight_note(field_rows),
        "watch": _watch(data),
        "evolution_note": _evolution_note(data.monthly),
        "chart_months": line_chart([(point.month, point.pct) for point in data.monthly]),
        "visible_ids": visible,
        "plan_url_ok": bool(url_or_empty("plans:plan", "X")),
        "detail_url_ok": bool(url_or_empty("plans:commitment", "X")),
        "no_visit_note": _no_visit_note(data),
        "can_export": can_export,
        "can_sync": perms.can_sync(user),
        "last_sync": _last_sync(),
        "export_url": filters.querystring(format="xlsx"),
        "late_url": (reverse("plans:late") + filters.querystring()) if can_export else "",
        "late_export_url": reverse("plans:late") + filters.querystring(format="xlsx"),
    })


@allowed(perms.can_view_late_list)
def late_list(request):
    filters = CoopFilters.from_request(request, perms.dashboard_cooperatives(request.user), DASHBOARD_KEYS)
    at = filters.at
    data = dashboard_data(filters.cooperatives, at=at, domain=filters.domain)
    if request.GET.get("format") == "xlsx":
        return xlsx_response(f"engagements_en_retard_{at:%Y-%m-%d}.xlsx", LATE_HEADERS, _late_xlsx_rows(data.late_rows),
                             title=gettext("Engagements en retard"))
    return render(request, "plans/retards.html", {
        "filters": filters,
        "data": data,
        "export_url": filters.querystring(format="xlsx"),
        "visible_ids": set(perms.scope_cooperatives(request.user).values_list("pk", flat=True)),
        "plan_url_ok": bool(url_or_empty("plans:plan", "X")),
        "detail_url_ok": bool(url_or_empty("plans:commitment", "X")),
        "situation": date_fr(at),
    })
