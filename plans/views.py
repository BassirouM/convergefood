"""Plans des coopératives : liste, plan d'une coopérative, visites, détail d'un engagement."""
from __future__ import annotations

from django.http import Http404
from django.shortcuts import render
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.exports import xlsx_response
from core.filters import LIST_KEYS, CoopFilters
from core.navigation import cooperative_tabs
from core.permissions import allowed
from plans import declarations, display
from plans.constants import CATEGORIES, SECTORS
from plans.models import Commitment, FollowUp
from plans.services import dashboard_data, plan_view, statuses_for

STALE_VISIT_DAYS = 30
LIST_HEADERS = [gettext_lazy("Code"), gettext_lazy("Coopérative"), gettext_lazy("Commune"), gettext_lazy("Filière"),
                gettext_lazy("Partenaire"), gettext_lazy("Engagements"), gettext_lazy("Réalisés"), gettext_lazy("En cours"),
                gettext_lazy("En retard"), gettext_lazy("Pas commencés"), gettext_lazy("Abandonnés"),
                gettext_lazy("Avancement (%)"), gettext_lazy("Dernière visite")]


def _url(name: str, *args) -> str:
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return ""


# --- liste des plans -------------------------------------------------------------------------------------


@allowed(perms.can_view_plans_list)
def plan_list(request):
    filters = CoopFilters.from_request(request, perms.scope_cooperatives(request.user), LIST_KEYS)
    data = dashboard_data(filters.cooperatives, domain=filters.domain)
    rows = data.by_coop
    if request.GET.get("format") == "xlsx":
        return xlsx_response(f"plans_engagement_{data.at:%Y-%m-%d}.xlsx", LIST_HEADERS, [
            [row.cooperative.code, row.cooperative.name, row.cooperative.commune,
             SECTORS.get(row.cooperative.sector, row.cooperative.sector),
             row.cooperative.partner.name if row.cooperative.partner_id else "", row.total, row.done,
             *[row.counts.get(key, 0) for key in ("en_cours", "en_retard", "pas_commence", "abandonne")],
             row.pct, row.last_visit] for row in rows
        ], title="Plans d'engagement")
    today = dates.today()
    stale = {row.cooperative.pk: (today - row.last_visit).days for row in rows
             if row.last_visit and (today - row.last_visit).days > STALE_VISIT_DAYS}
    return render(request, "plans/liste.html", {
        "filters": filters,
        "data": data,
        "rows": rows,
        "stale": stale,
        "states": [(key, CATEGORIES[key]) for key in ("realise", "en_cours", "en_retard", "pas_commence", "abandonne")],
        "export_url": filters.querystring(format="xlsx"),
        "can_import": perms.can_import(request.user),
    })


# --- plan d'une coopérative --------------------------------------------------------------------------------


def _back_link(user, cooperative) -> tuple[str, str]:
    if perms.is_cooperative(user):
        url = _url("plans:coop_home")
        return (url, gettext("Mon plan")) if url else (reverse("plans:dashboard"), gettext("Tableau de bord"))
    return reverse("plans:list"), gettext("Tous les plans")


def _plan_context(request, code: str, tab: str) -> dict:
    cooperative = perms.get_visible_cooperative(request.user, code)
    plan = plan_view(cooperative)
    back_url, back_label = _back_link(request.user, cooperative)
    return {
        "cooperative": cooperative,
        "plan": plan,
        "plan_title": display.plan_title(cooperative),
        "plots": display.plan_plots(plan),
        "tabs": cooperative_tabs(cooperative, tab, request.user),
        "back_url": back_url,
        "back_label": back_label,
        "states": [(key, display.group_label(key, plan.counts.get(key, 0)), plan.counts.get(key, 0))
                   for key in display.PLOT_ORDER if plan.counts.get(key, 0) or key != "abandonne"],
    }


def plan_detail(request, code: str):
    context = _plan_context(request, code, "engagements")
    context["groups"] = display.plan_groups(context["plan"])
    return render(request, "plans/plan.html", context)


def plan_visits(request, code: str):
    context = _plan_context(request, code, "visites")
    cooperative = context["cooperative"]
    followups = FollowUp.objects.filter(commitment__plan__cooperative=cooperative).select_related("commitment")
    context["visits"] = display.visit_views(followups)
    return render(request, "plans/visites.html", context)


# --- détail d'un engagement ----------------------------------------------------------------------------------


def commitment_detail(request, code: str):
    commitment = (Commitment.objects.select_related("plan__cooperative__partner")
                  .filter(code=str(code).upper()).first())
    if commitment is None or not perms.can_view_cooperative(request.user, commitment.plan.cooperative):
        raise Http404(gettext("Engagement introuvable."))
    cooperative = commitment.plan.cooperative
    status = statuses_for([commitment])[commitment.pk]
    visits = display.visit_views(commitment.followups.all(), {commitment.pk: commitment})
    back_url = reverse("plans:plan", args=[cooperative.code])
    if perms.is_cooperative(request.user):
        back_url = _url("plans:coop_home") or back_url
    return render(request, "plans/engagement.html", {
        "commitment": commitment,
        "cooperative": cooperative,
        "status": status,
        "state_label": CATEGORIES[status.category],
        "target": display.target_view(commitment, status),
        "precision": display.progress_text(commitment, status, with_unit=True),
        "due_text": display.due_text(commitment, status),
        "verifier": display.verifier_label(visits),
        "visits": visits,
        "declaration_box": declarations.box_for(request.user, commitment),
        "back_url": back_url,
        "plan_url": reverse("plans:plan", args=[cooperative.code]),
    })
