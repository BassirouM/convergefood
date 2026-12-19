"""Espace coopérative sur téléphone (/ma-cooperative/) : le plan, la comparaison avec la filière, les visites."""
from __future__ import annotations

from django.shortcuts import redirect, render
from django.urls import reverse

from core import dates
from core import permissions as perms
from plans import display
from plans.models import Cooperative, FollowUp
from plans.services import plan_view, sector_average

LATEST_VISITS = 3
# En dessous de trois coopératives, la moyenne laisserait deviner le chiffre d'une autre : pas de comparaison.
MIN_COMPARED = 3


def _own_cooperative(user) -> Cooperative | None:
    cooperative_id = perms.user_cooperative_id(user)
    if cooperative_id is None:
        return None
    return Cooperative.objects.select_related("partner").filter(pk=cooperative_id).first()


def _comparison(cooperative: Cooperative, own_pct: int) -> dict | None:
    average, count = sector_average(cooperative.sector)
    if count < MIN_COMPARED:
        return None
    return {"own": own_pct, "average": average, "count": count, "sector": cooperative.get_sector_display()}


def coop_home(request):
    """Accueil d'un compte coopérative ; les autres comptes vont au tableau de bord."""
    cooperative = _own_cooperative(request.user) if perms.is_cooperative(request.user) else None
    if cooperative is None:
        return redirect("plans:dashboard")
    plan = plan_view(cooperative)
    followups = FollowUp.objects.filter(commitment__plan__cooperative=cooperative).select_related("commitment")
    return render(request, "coop/mon_plan.html", {
        "cooperative": cooperative,
        "plan": plan,
        "plan_title": display.plan_title(cooperative),
        "plots": display.plan_plots(plan),
        "groups": display.plan_groups(plan),
        "comparison": _comparison(cooperative, plan.pct),
        "visits": display.visit_views(followups)[:LATEST_VISITS],
        "visits_url": reverse("plans:plan_visits", args=[cooperative.code]),
        "at": dates.today(),
    })
