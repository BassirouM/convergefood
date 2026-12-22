"""Accueil de la plateforme : les régions du projet, les données Kobo et ce que chaque module apporte."""
from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Count, Sum

from core import modules
from core import permissions as perms
from core.numbers import pct


@dataclass(frozen=True)
class RegionRow:
    name: str
    office: str
    cooperatives: int
    plans: int
    members: int
    women_members: int

    @property
    def women_pct(self) -> int:
        return pct(self.women_members, self.members)


@dataclass(frozen=True)
class ModuleLine:
    module: modules.ModuleSpec
    summary: modules.Summary


def region_rows(cooperatives) -> list[RegionRow]:
    """Une ligne par région du projet (même vide), puis les autres régions trouvées dans les données."""
    from core.programme import region_name
    from plans.constants import PROJECT_REGIONS

    stats = {row["region"]: row for row in cooperatives.values("region").annotate(
        coops=Count("pk"), members_sum=Sum("members"), women_sum=Sum("women_members"))}
    with_plan = dict(cooperatives.filter(plans__isnull=False).values("region")
                     .annotate(n=Count("pk", distinct=True)).values_list("region", "n"))
    names = list(PROJECT_REGIONS) + sorted(name for name in stats if name not in PROJECT_REGIONS)
    rows = []
    for name in names:
        row = stats.get(name, {})
        rows.append(RegionRow(
            name=region_name(name), office=PROJECT_REGIONS.get(name, ""), cooperatives=row.get("coops", 0),
            plans=with_plan.get(name, 0), members=row.get("members_sum") or 0, women_members=row.get("women_sum") or 0,
        ))
    return rows


def module_lines(user) -> list[ModuleLine]:
    """Modules actifs et installés qui savent se résumer (point d'extension `home_summary`)."""
    lines = []
    for module in modules.active_modules():
        function = modules.hook(module, "home_summary")
        summary = function(user) if function is not None else None
        if summary is not None:
            lines.append(ModuleLine(module, summary))
    return lines


def coop_module_lines(cooperative) -> list[ModuleLine]:
    """Ce que chaque module dit d'une coopérative (point d'extension `coop_summary`), pour son accueil."""
    lines = []
    for module in modules.active_modules():
        function = modules.hook(module, "coop_summary")
        summary = function(cooperative) if function is not None else None
        if summary is not None:
            lines.append(ModuleLine(module, summary))
    return lines


def last_kobo_sync():
    from kobo.models import SyncRun

    return SyncRun.objects.filter(failed=False).order_by("-started_at").first()


def overview(user) -> dict:
    cooperatives = perms.dashboard_cooperatives(user)
    regions = region_rows(cooperatives)
    waiting = [row.name for row in regions if row.office and not row.cooperatives]
    return {
        "regions": regions,
        "waiting_regions": waiting,
        "nothing_loaded": not any(row.cooperatives for row in regions),
        "module_lines": module_lines(user),
        "planned": modules.planned_modules(),
        "last_sync": last_kobo_sync(),
    }
