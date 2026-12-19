"""Le module « Prix des marchés » : ce qu'il apporte à la plateforme (voir `core/modules.py`)."""
from core.modules import AlertType, ModuleSpec, NavEntry
from kobo.registry import KoboForm

MODULE = ModuleSpec(
    "prix", "Prix des marchés",
    "Relevé de la semaine sur six marchés pour huit produits, variations et alertes.",
    "prix", setting="prix", order=60, urls="prices.urls", audience="Coopératives, acheteurs, MINADER",
    nav=(NavEntry("prices", "Prix", "prix", "prices:table", order=60, group="activites"),),
    coop_tabs=(NavEntry("coop_prices", "Prix", "prix", "prices:coop_tab", order=40, prefixes=("/prix/",)),),
    forms=(KoboForm(
        "prix", "Relevé de prix", "releve_prix", "prix", "aDemoReleveDePrix27",
        "KOBO_MOCK_ASSET_UID_PRIX", "KOBO_ASSET_UID_PRIX", "prices.kobo.apply_survey", 43_730_000,
        "Prix de la semaine sur un marché pour les huit produits suivis.",
        clear="prices.kobo.clear",
        fields=("marche", "semaine", "source"),
        xlsform="prices.kobo.xlsform",
    ),),
    alert_types=(AlertType("variation_prix", "Forte variation de prix", "prix"),),
    hooks={"alerts": "prices.services.price_alerts", "demo_reset": "prices.demo.reset", "demo_load": "prices.demo.load",
           "demo_checks": "prices.demo.checks", "home_summary": "prices.services.home_summary",
           "coop_summary": "prices.services.coop_summary", "references": "prices.reference.references",
           "coverage": "prices.coverage.coverage"},
)
