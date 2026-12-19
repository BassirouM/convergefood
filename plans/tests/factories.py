"""Petits constructeurs de données pour les tests (aucun fichier, aucun réseau)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from itertools import count

from plans.models import Commitment, Cooperative, FollowUp, Market, Partner, Plan

_ids = count(1)


def partner(code: str = "A") -> Partner:
    return Partner.objects.get_or_create(code=code, defaults={"name": f"Partenaire {code}"})[0]


def market(code: str = "YAG", name: str = "Yagoua") -> Market:
    return Market.objects.get_or_create(code=code, defaults={"name": name})[0]


def cooperative(code: str = "TST", name: str = "Essai", partner_code: str = "A", **extra) -> Cooperative:
    defaults = {
        "name": name,
        "region": "Extrême-Nord",
        "department": "Mayo-Danay",
        "commune": "Yagoua",
        "sector": "riz",
        "partner": partner(partner_code),
        "members": 40,
        "women_members": 20,
    }
    defaults.update(extra)
    return Cooperative.objects.get_or_create(code=code, defaults=defaults)[0]


def plan(coop: Cooperative | None = None, year: int = 2027) -> Plan:
    coop = coop or cooperative()
    return Plan.objects.get_or_create(cooperative=coop, year=year, defaults={"title": f"Plan d'engagement {year}"})[0]


def commitment(code: str, due: date, coop: Cooperative | None = None, domain: str = "pratiques",
               target=None, unit: str = "", text: str = "Engagement d'essai") -> Commitment:
    return Commitment.objects.create(
        code=code,
        plan=plan(coop),
        domain=domain,
        text=text,
        owner_role="Présidence",
        target=Decimal(str(target)) if target is not None else None,
        unit=unit,
        due_date=due,
    )


def followup(item: Commitment, visit: date, state: str, value=None, kobo_id: int | None = None,
             submitted_at: datetime | None = None, comment: str = "") -> FollowUp:
    return FollowUp.objects.create(
        commitment=item,
        kobo_id=kobo_id or 9_000_000 + next(_ids),
        visit_date=visit,
        state=state,
        value=Decimal(str(value)) if value is not None else None,
        comment=comment,
        submitted_by="agent_b",
        submitted_at=submitted_at or datetime(visit.year, visit.month, visit.day, 9, 0, tzinfo=timezone.utc),
    )
