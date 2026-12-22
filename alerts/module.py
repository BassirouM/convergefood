"""Le module « Alertes » : il rassemble les alertes que les autres modules produisent."""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "alertes", _("Alertes"),
    _("Retards, échéances proches, coopératives sans visite, stocks bas et fortes variations de prix."),
    "alertes", setting="alertes", order=40, urls="alerts.urls", audience=_("Sous-bureau, agents, coopératives"),
    nav=(NavEntry("alerts", _("Alertes"), "alertes", "alerts:list", order=40, badge="alerts.services.alert_count", group="suivi"),),
    coop_tabs=(NavEntry("coop_alerts", _("Alertes"), "alertes", "alerts:coop_tab", order=60, prefixes=("/alertes/",),
                        badge="alerts.services.alert_count"),),
    hooks={"demo_checks": "alerts.demo.checks"},
)
