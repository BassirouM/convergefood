"""Alertes du suivi des plans : engagements en retard, échéances proches, coopératives sans visite."""
from __future__ import annotations

from datetime import date

from django.urls import reverse

from core import dates
from core import permissions as perms
from core.templatetags.fr import date_fr, jours
from plans.constants import CATEGORIES, DOMAINS
from plans.services import NEAR_DUE_DAYS, NO_VISIT_DAYS, dashboard_data

NBSP = "\u00a0"


def _quoted(text: str) -> str:
    return f"«{NBSP}{text}{NBSP}»"


def _late(row) -> object:
    from core.modules import HIGH, Alert

    item, status = row.commitment, row.status
    return Alert(
        type="engagement_en_retard", level=HIGH,
        title=f"{row.cooperative.name}{NBSP}: {_quoted(item.text)} est en retard de {jours(status.days_late)}.",
        detail=(f"Échéance le {date_fr(item.due_date)}, domaine {DOMAINS.get(item.domain, item.domain).lower()}. "
                + (f"Dernière visite le {date_fr(status.last_visit)}." if status.last_visit else "Aucune visite.")),
        url=reverse("plans:commitment", args=[item.code]), cooperative=row.cooperative,
        sort_key=(-status.days_late, row.cooperative.name, item.code),
    )


def _near(row) -> object:
    from core.modules import MEDIUM, Alert

    item, status = row.commitment, row.status
    return Alert(
        type="echeance_proche", level=MEDIUM,
        title=(f"{row.cooperative.name}{NBSP}: {_quoted(item.text)} arrive à échéance le "
               f"{date_fr(item.due_date, 'court')} (dans {jours(status.days_left)})."),
        detail=f"État actuel{NBSP}: {CATEGORIES.get(status.category, status.category).lower()}.",
        url=reverse("plans:commitment", args=[item.code]), cooperative=row.cooperative,
        sort_key=(status.days_left, row.cooperative.name, item.code),
    )


def _no_visit(row) -> object:
    from core.modules import HIGH, Alert

    if row.last_visit is None:
        title = f"{row.cooperative.name} n'a encore reçu aucune visite."
    else:
        title = (f"{row.cooperative.name} n'a pas reçu de visite depuis {jours(row.days)} "
                 f"(dernière visite le {date_fr(row.last_visit, 'court')}).")
    return Alert(
        type="sans_visite", level=HIGH, title=title,
        detail=f"Une visite au moins tous les {NO_VISIT_DAYS} jours. Partenaire{NBSP}: {row.cooperative.partner.name}.",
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
