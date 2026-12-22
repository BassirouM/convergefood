"""Page des alertes (équipes) et onglet « Alertes » de l'espace coopérative."""
from __future__ import annotations

from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext, pgettext

from alerts.services import LEVELS, compute_alerts, group_by_level
from core import permissions as perms
from core.filters import CoopFilters, ExtraFilter
from core.modules import alert_types

KEYS = ("type", "niveau", "cooperative")


@perms.requires_module("alertes")
def alert_list(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("alerts:coop_tab")
    every = compute_alerts(user)
    present = {alert.type for alert in every}
    filters = CoopFilters.from_request(request, perms.alert_cooperatives(user), KEYS, extra={
        "type": ExtraFilter(gettext("Type"), pgettext("filtre", "tous"),
                            tuple((key, kind.label) for key, kind in alert_types().items() if key in present)),
        "niveau": ExtraFilter(gettext("Niveau"), pgettext("filtre", "tous"), tuple(LEVELS.items())),
    })
    values = filters.values
    alerts = [alert for alert in every
              if (not values.get("type") or alert.type == values["type"])
              and (not values.get("niveau") or alert.level == values["niveau"])
              and (not values.get("cooperative")
                   or (alert.cooperative is not None and alert.cooperative.code == values["cooperative"]))]
    return render(request, "alerts/liste.html", {
        "filters": filters, "alerts": alerts, "groups": group_by_level(alerts), "total": len(every),
    })


@perms.requires_module("alertes")
def coop_tab(request):
    user = request.user
    if not perms.is_cooperative(user):
        return redirect("alerts:list")
    cooperative = perms.scope_cooperatives(user).first()
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    alerts = compute_alerts(user)
    return render(request, "alerts/onglet.html", {"cooperative": cooperative, "alerts": alerts,
                                                  "groups": group_by_level(alerts)})
