"""Module d'essai : il prouve qu'un module se branche sans toucher au reste de la plateforme."""
from core.modules import AlertType, ModuleSpec, NavEntry
from kobo.registry import KoboForm

HERE = "core.tests.sample_module"

MODULE = ModuleSpec(
    "exemple", "Module d'essai", "Un module branché par les tests.", "plans", setting="exemple", order=900,
    urls=f"{HERE}.urls",
    nav=(NavEntry("exemple", "Essai", "plans", "exemple:home", order=900),),
    coop_tabs=(NavEntry("coop_exemple", "Essai", "plans", "exemple:home", order=900),),
    record_tabs=(NavEntry("exemple", "Essai", "plans", "exemple:record", order=15),),  # entre « Engagements » et « Visites »
    forms=(KoboForm(
        "exemple", "Relevé d'essai", "releve_essai", "exemple", "aDemoReleveEssai27",
        "KOBO_MOCK_ASSET_UID_EXEMPLE", "KOBO_ASSET_UID_EXEMPLE", f"{HERE}.kobo.apply_record", 49_730_000,
        "Un relevé d'essai.", fields=("cooperative", "valeur"), xlsform=f"{HERE}.kobo.xlsform",
    ),),
    hooks={"alerts": f"{HERE}.kobo.alerts", "home_summary": f"{HERE}.kobo.home_summary"},
    alert_types=(AlertType("exemple", "Alerte d'essai", "prix"),),
    media={"exemple": f"{HERE}.kobo.file_visible"},
)
