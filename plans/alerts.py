"""Alertes du suivi des plans : engagements en retard, échéances proches, coopératives sans visite."""
from __future__ import annotations

from datetime import date

from django.urls import reverse
from django.utils.translation import gettext

from core import dates
from core import permissions as perms
from core.templatetags.fr import date_fr, english, jours
from plans.constants import CATEGORIES, DOMAINS
from plans.services import NEAR_DUE_DAYS, NO_VISIT_DAYS, dashboard_data

NBSP = "\u00a0"


def _quoted(text: str) -> str:
    return f"\u201c{text}\u201d" if english() else f"«{NBSP}{text}{NBSP}»"


def _late(row) -> object:
    from core.modules import HIGH, Alert

    item, status = row.commitment, row.status
    return Alert(
        type="engagement_en_retard", level=HIGH,
        title=gettext("%(coop)s\u00a0: %(item)s est en retard de %(days)s.") % {
            "coop": row.cooperative.name, "item": _quoted(item.text), "days": jours(status.days_late)},
        detail=(gettext("Échéance le %(date)s, domaine %(domain)s. ") % {
            "date": date_fr(item.due_date), "domain": DOMAINS.get(item.domain, item.domain).lower()}
                + (gettext("Dernière visite le %(date)s.") % {"date": date_fr(status.last_visit)}
                   if status.last_visit else gettext("Aucune visite."))),
        url=reverse("plans:commitment", args=[item.code]), cooperative=row.cooperative,
        sort_key=(-status.days_late, row.cooperative.name, item.code),
    )


def _near(row) -> object:
    from core.modules import MEDIUM, Alert

    item, status = row.commitment, row.status
    return Alert(
        type="echeance_proche", level=MEDIUM,
        title=gettext("%(coop)s\u00a0: %(item)s arrive à échéance le %(date)s (dans %(days)s).") % {
            "coop": row.cooperative.name, "item": _quoted(item.text), "date": date_fr(item.due_date, "court"),
            "days": jours(status.days_left)},
        detail=gettext("État actuel\u00a0: %(state)s.") % {"state": CATEGORIES.get(status.category, status.category).lower()},
        url=reverse("plans:commitment", args=[item.code]), cooperative=row.cooperative,
        sort_key=(status.days_left, row.cooperative.name, item.code),
    )


def _no_visit(row) -> object:
    from core.modules import HIGH, Alert

    if row.last_visit is None:
        title = gettext("%(coop)s n'a encore reçu aucune visite.") % {"coop": row.cooperative.name}
    else:
        title = gettext("%(coop)s n'a pas reçu de visite depuis %(days)s (dernière visite le %(date)s).") % {
            "coop": row.cooperative.name, "days": jours(row.days), "date": date_fr(row.last_visit, "court")}
    return Alert(
        type="sans_visite", level=HIGH, title=title,
        detail=gettext("Une visite au moins tous les %(days)s jours. Partenaire\u00a0: %(partner)s.") % {
            "days": NO_VISIT_DAYS, "partner": row.cooperative.partner.name},
        url=reverse("plans:plan", args=[row.cooperative.code]), cooperative=row.cooperative,
        sort_key=(-(row.days if row.days is not None else 10**6), row.cooperative.name),
    )


def plan_alerts(user, at: date | None = None) -> list:
    """Point d'extension « alerts » du suivi des plans, pour les coopératives du compte.
    Les comptes d'une coopérative ne reçoivent pas l'alerte « sans visite » : elle s'adresse aux équipes."""
    data = dashboard_data(perms.alert_cooperatives(user), at or dates.today())
    alerts = [_late(row) for row in data.late_rows] + [_near(row) for row in data.near_rows]
    if not perms.is_cooperative(user):
        alerts += [_no_visit(row) for row in data.no_visit_rows]
    return alerts


__all__ = ["plan_alerts", "NEAR_DUE_DAYS"]
