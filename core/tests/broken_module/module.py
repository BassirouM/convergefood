"""Module d'essai dont les chemins ne mènent nulle part : le contrôle `manage.py check` doit tous les nommer."""
from core.modules import ModuleSpec, NavEntry
from kobo.registry import KoboForm

HERE = "core.tests.broken_module"

MODULE = ModuleSpec(
    "casse", "Module mal branché", "Ses fonctions n'existent pas.", "plans", setting="casse", order=950,
    nav=(NavEntry("casse", "Cassé", "plans", "core:home", order=950, allowed=f"{HERE}.module.nobody"),
         NavEntry("casse_compte", "Cassé aussi", "plans", "core:home", order=951, badge=f"{HERE}.nowhere.count")),
    record_tabs=(NavEntry("casse_fiche", "Cassé", "plans", "core:home", allowed=f"{HERE}.module.nobody_either"),),
    forms=(KoboForm(
        "casse", "Formulaire cassé", "formulaire_casse", "casse", "aDemoCasse27",
        "KOBO_MOCK_ASSET_UID_CASSE", "KOBO_ASSET_UID_CASSE", f"{HERE}.kobo.apply", 48_730_000,
        clear=f"{HERE}.module.clear", xlsform=f"{HERE}.kobo.xlsform",
    ),),
    hooks={"alerts": f"{HERE}.module.no_alerts"},
    media={"casse": f"{HERE}.module.no_rule"},
)
