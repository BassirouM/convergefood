"""Le module « Stocks des magasins » : ce qu'il apporte à la plateforme (voir `core/modules.py`)."""
from django.utils.translation import gettext_lazy as _

from core.modules import AlertType, ModuleSpec, NavEntry
from kobo.registry import KoboForm

MODULE = ModuleSpec(
    "stocks", _("Stocks des magasins"),
    _("Entrées et sorties, soldes, seuils d'alerte, fiche de stock imprimable."),
    "stock", setting="stocks", order=50, urls="stock.urls", audience=_("Coopératives, agents, sous-bureau"),
    nav=(NavEntry("stock", _("Stocks"), "stock", "stock:list", order=50, group="activites"),),
    coop_tabs=(NavEntry("coop_stock", _("Stock"), "stock", "stock:coop_tab", order=30, prefixes=("/stocks/",)),),
    record_tabs=(NavEntry("stock", _("Stock"), "stock", "stock:cooperative", order=30),),
    forms=(KoboForm(
        "stock", "Mouvement de stock", "mouvement_stock", "stocks", "aDemoMouvementStock27",
        "KOBO_MOCK_ASSET_UID_STOCK", "KOBO_ASSET_UID_STOCK", "stock.kobo.apply_movement", 42_730_000,
        _("Entrée ou sortie d'un article dans le magasin d'une coopérative."),
        clear="stock.kobo.clear",
        fields=("cooperative", "type_mouvement", "article", "quantite", "date_mouvement", "motif", "piece"),
        xlsform="stock.kobo.xlsform",
    ),),
    alert_types=(AlertType("stock_bas", _("Stock bas"), "stock"),),
    hooks={"alerts": "stock.services.stock_alerts", "coop_actions": "stock.actions.coop_actions", "demo_reset": "stock.demo.reset", "demo_load": "stock.demo.load",
           "demo_checks": "stock.demo.checks", "home_summary": "stock.services.home_summary",
           "coop_summary": "stock.services.coop_summary", "references": "stock.reference.references",
           "coverage": "stock.coverage.coverage"},
)
