"""Règles de calcul : une seule source pour tout l'affichage, les alertes et le courriel.

À une date D, un engagement prend la catégorie : réalisé, abandonné, en retard, en cours ou pas commencé.
Les suivis pris en compte sont ceux dont la date de visite est ≤ D, triés par date de visite,
heure d'envoi puis identifiant Kobo ; le dernier donne l'état, le dernier qui a une valeur donne la valeur.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.db.models import Max, Sum
from django.utils.translation import gettext

from core import dates
from core.numbers import pct
from core.text_db import french_order
from plans.constants import CATEGORIES, DOMAINS, NEAR_DUE_DAYS, NO_VISIT_DAYS, REFUSED
from plans.models import Commitment, Cooperative, FollowUp

DONE, DROPPED, LATE, ONGOING, NOT_STARTED = "realise", "abandonne", "en_retard", "en_cours", "pas_commence"
CLOSED_STATES = {DONE, DROPPED}


@dataclass(frozen=True)
class CommitmentStatus:
    state: str
    value: Decimal | None
    category: str
    days_late: int
    days_left: int
    last_visit: date | None
    near_due: bool


@dataclass(frozen=True)
class CommitmentRow:
    cooperative: Cooperative
    commitment: Commitment
    status: CommitmentStatus

    @property
    def days(self) -> int:
        return self.status.days_late if self.status.category == LATE else self.status.days_left


@dataclass(frozen=True)
class NoVisitRow:
    cooperative: Cooperative
    last_visit: date | None
    days: int | None


@dataclass(frozen=True)
class ProgressRow:
    cooperative: Cooperative
    done: int
    total: int
    pct: int
    last_visit: date | None = None
    counts: dict = field(default_factory=dict)
    items: tuple = ()  # (engagement, état) de chaque engagement : une case par engagement au tableau de bord


@dataclass(frozen=True)
class DomainRow:
    domain: str
    label: str
    done: int
    total: int
    pct: int


@dataclass(frozen=True)
class MonthPoint:
    month: date
    at: date
    done: int
    total: int
    pct: int


@dataclass(frozen=True)
class DashboardData:
    at: date
    coops_total: int
    plans_loaded: int
    engagements: int
    by_category: dict
    progress_pct: int
    late_rows: list
    late_coops: int
    no_visit_rows: list
    by_coop: list
    by_domain: list
    monthly: list
    near_rows: list
    members: int
    women_members: int

    @property
    def women_pct(self) -> int:
        return pct(self.women_members, self.members)


# --- Statut d'un engagement ------------------------------------------------------------------


def _category(state: str, due: date, at: date) -> str:
    if state == DONE:
        return DONE
    if state == DROPPED:
        return DROPPED
    if due < at:
        return LATE
    if state == ONGOING:
        return ONGOING
    return NOT_STARTED


def build_status(commitment: Commitment, visits: list[dict], at: date) -> CommitmentStatus:
    """`visits` : suivis de l'engagement à la date `at`, déjà triés (voir `statuses_for`)."""
    state = visits[-1]["state"] if visits else NOT_STARTED
    value = next((v["value"] for v in reversed(visits) if v["value"] is not None), None)
    last_visit = visits[-1]["visit_date"] if visits else None
    category = _category(state, commitment.due_date, at)
    days_left = (commitment.due_date - at).days
    return CommitmentStatus(
        state=state,
        value=value,
        category=category,
        days_late=(at - commitment.due_date).days if category == LATE else 0,
        days_left=days_left,
        last_visit=last_visit,
        near_due=state not in CLOSED_STATES and 0 <= days_left <= NEAR_DUE_DAYS,
    )


def statuses_for(commitments, at: date | None = None) -> dict[int, CommitmentStatus]:
    """Statut de chaque engagement à la date `at` (aujourd'hui par défaut), en une requête."""
    at = at or dates.today()
    items = list(commitments)
    visits: dict[int, list[dict]] = defaultdict(list)
    rows = (
        FollowUp.objects.filter(commitment_id__in=[item.pk for item in items], visit_date__lte=at)
        .exclude(validation_status=REFUSED)
        .order_by("visit_date", "submitted_at", "kobo_id")
        .values("commitment_id", "state", "value", "visit_date")
    )
    for row in rows:
        visits[row["commitment_id"]].append(row)
    return {item.pk: build_status(item, visits[item.pk], at) for item in items}


# --- Coopératives ------------------------------------------------------------------------------


def commitments_of(cooperatives, domain: str | None = None):
    queryset = Commitment.objects.filter(plan__cooperative__in=cooperatives).select_related(
        "plan", "plan__cooperative", "plan__cooperative__partner"
    )
    if domain:
        queryset = queryset.filter(domain=domain)
    return queryset.order_by("code")


def last_visits(cooperatives, at: date) -> dict[int, date]:
    rows = (
        FollowUp.objects.filter(commitment__plan__cooperative__in=cooperatives, visit_date__lte=at)
        .exclude(validation_status=REFUSED)
        .values("commitment__plan__cooperative_id")
        .annotate(last=Max("visit_date"))
    )
    return {row["commitment__plan__cooperative_id"]: row["last"] for row in rows}


def cooperative_progress(cooperative: Cooperative, at: date | None = None) -> tuple[int, int, int]:
    """(réalisés, engagements, avancement en %) d'une coopérative."""
    items = list(commitments_of([cooperative]))
    statuses = statuses_for(items, at)
    done = sum(1 for status in statuses.values() if status.category == DONE)
    return done, len(items), pct(done, len(items))


def count_categories(statuses) -> dict[str, int]:
    counts = {key: 0 for key in CATEGORIES}
    for status in statuses:
        counts[status.category] += 1
    return counts


def first_month_with_visit(cooperatives) -> date | None:
    first = (
        FollowUp.objects.filter(commitment__plan__cooperative__in=cooperatives)
        .exclude(validation_status=REFUSED)
        .order_by("visit_date")
        .values_list("visit_date", flat=True)
        .first()
    )
    return first.replace(day=1) if first else None


def monthly_points(items: list[Commitment], cooperatives, at: date) -> list[MonthPoint]:
    start = first_month_with_visit(cooperatives)
    if start is None or not items or start > at:
        return []
    points = []
    month = start
    last_month = at.replace(day=1)
    while month <= last_month:
        moment = at if month == last_month else dates.month_end(month.year, month.month)
        statuses = statuses_for(items, moment)
        done = sum(1 for status in statuses.values() if status.category == DONE)
        points.append(MonthPoint(month=month, at=moment, done=done, total=len(items), pct=pct(done, len(items))))
        month = date(month.year + (month.month // 12), month.month % 12 + 1, 1)
    return points


def dashboard_data(cooperatives, at: date | None = None, domain: str | None = None) -> DashboardData:
    """Tous les chiffres du tableau de bord pour les coopératives retenues par les filtres."""
    at = at or dates.today()
    coops = list(cooperatives.select_related("partner").order_by(*french_order("name")))
    items = list(commitments_of(coops, domain))
    statuses = statuses_for(items, at)
    by_category = count_categories(statuses.values())
    visits = last_visits(coops, at)

    per_coop: dict[int, list[Commitment]] = defaultdict(list)
    for item in items:
        per_coop[item.plan.cooperative_id].append(item)

    late_rows = sorted(
        (CommitmentRow(item.plan.cooperative, item, statuses[item.pk]) for item in items
         if statuses[item.pk].category == LATE),
        key=lambda row: (-row.status.days_late, row.cooperative.name, row.commitment.code),
    )
    near_rows = sorted(
        (CommitmentRow(item.plan.cooperative, item, statuses[item.pk]) for item in items
         if statuses[item.pk].near_due),
        key=lambda row: (row.commitment.due_date, row.cooperative.name, row.commitment.code),
    )

    by_coop = []
    for coop in coops:
        coop_items = per_coop.get(coop.pk, [])
        counts = count_categories(statuses[item.pk] for item in coop_items)
        by_coop.append(ProgressRow(
            cooperative=coop,
            done=counts[DONE],
            total=len(coop_items),
            pct=pct(counts[DONE], len(coop_items)),
            last_visit=visits.get(coop.pk),
            counts=counts,
            items=tuple((item, statuses[item.pk]) for item in coop_items),
        ))
    by_coop.sort(key=lambda row: (-row.pct, row.cooperative.name))

    no_visit_rows = []
    for coop in coops:
        last = visits.get(coop.pk)
        days = (at - last).days if last else None
        if last is None or days > NO_VISIT_DAYS:
            no_visit_rows.append(NoVisitRow(coop, last, days))
    no_visit_rows.sort(key=lambda row: (-(row.days if row.days is not None else 10**6), row.cooperative.name))

    by_domain = []
    for code, label in DOMAINS.items():
        domain_statuses = [statuses[item.pk] for item in items if item.domain == code]
        done = sum(1 for status in domain_statuses if status.category == DONE)
        by_domain.append(DomainRow(code, label, done, len(domain_statuses), pct(done, len(domain_statuses))))

    totals = Cooperative.objects.filter(pk__in=[coop.pk for coop in coops]).aggregate(
        members=Sum("members"), women=Sum("women_members")
    )
    return DashboardData(
        at=at,
        coops_total=len(coops),
        plans_loaded=sum(1 for coop in coops if coop.plans.exists()),
        engagements=len(items),
        by_category=by_category,
        progress_pct=pct(by_category[DONE], len(items)),
        late_rows=late_rows,
        late_coops=len({row.cooperative.pk for row in late_rows}),
        no_visit_rows=no_visit_rows,
        by_coop=by_coop,
        by_domain=by_domain,
        monthly=monthly_points(items, coops, at),
        near_rows=near_rows,
        members=totals["members"] or 0,
        women_members=totals["women"] or 0,
    )


# --- Plan d'une coopérative ---------------------------------------------------------------------


@dataclass(frozen=True)
class PlanView:
    cooperative: Cooperative
    rows: list
    groups: list
    done: int
    total: int
    pct: int
    last_visit: date | None
    counts: dict


def plan_view(cooperative: Cooperative, at: date | None = None) -> PlanView:
    """Engagements d'une coopérative avec leur statut, groupés pour la page du plan."""
    from plans.constants import CATEGORY_PLURALS, GROUP_ORDER

    at = at or dates.today()
    items = list(commitments_of([cooperative]))
    statuses = statuses_for(items, at)
    rows = [CommitmentRow(cooperative, item, statuses[item.pk]) for item in items]
    counts = count_categories(statuses.values())
    groups = []
    for category in GROUP_ORDER:
        members = [row for row in rows if row.status.category == category]
        if category == LATE:
            members.sort(key=lambda row: (-row.status.days_late, row.commitment.code))
        elif category in (ONGOING, NOT_STARTED):
            members.sort(key=lambda row: (row.commitment.due_date, row.commitment.code))
        if members:
            groups.append({"category": category, "label": CATEGORY_PLURALS[category], "rows": members})
    visits = [status.last_visit for status in statuses.values() if status.last_visit]
    return PlanView(
        cooperative=cooperative,
        rows=rows,
        groups=groups,
        done=counts[DONE],
        total=len(items),
        pct=pct(counts[DONE], len(items)),
        last_visit=max(visits) if visits else None,
        counts=counts,
    )


def sector_average(sector: str, at: date | None = None) -> tuple[int, int]:
    """Avancement moyen des coopératives d'une filière (comparaison anonyme) : (pourcentage, nombre)."""
    coops = Cooperative.objects.filter(sector=sector)
    items = list(commitments_of(coops))
    statuses = statuses_for(items, at)
    done = sum(1 for status in statuses.values() if status.category == DONE)
    return pct(done, len(items)), coops.count()


def home_summary(user):
    """Chiffres du module « Plans d'engagement » sur l'accueil de la plateforme (point d'extension)."""
    from django.urls import reverse

    from core import dates
    from core import permissions as perms
    from core.modules import Figure, Summary, plural

    data = dashboard_data(perms.dashboard_cooperatives(user), at=dates.today())
    if not data.engagements:
        return Summary(url=reverse("plans:dashboard"), figures=(), note=gettext("Aucun plan chargé pour l'instant."))
    return Summary(url=reverse("plans:dashboard"), figures=(
        Figure(data.plans_loaded, plural(data.plans_loaded, gettext("plan chargé"), gettext("plans chargés"))),
        Figure(data.engagements, plural(data.engagements, gettext("engagement"), gettext("engagements"))),
        Figure(data.progress_pct, gettext("d'avancement moyen"), percent=True),
        Figure(len(data.late_rows), gettext("en retard"), alert=bool(data.late_rows)),
    ))


def coop_summary(cooperative):
    """Chiffres du plan sur l'accueil d'une coopérative (point d'extension `coop_summary`)."""
    from django.urls import reverse

    from core.modules import Figure, Summary, plural

    plan = plan_view(cooperative)
    url = reverse("plans:coop_home")
    if not plan.total:
        return Summary(url=url, figures=(), note=gettext("Aucun plan chargé pour l'instant."), label=gettext("Plan d'engagement"))
    late = plan.counts.get("en_retard", 0)
    return Summary(url=url, label=gettext("Plan d'engagement"), figures=(
        Figure(plan.pct, gettext("réalisés"), percent=True),
        Figure(late, gettext("en retard"), alert=bool(late)),
        Figure(plan.total, plural(plan.total, gettext("engagement"), gettext("engagements"))),
    ))

