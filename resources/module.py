"""Le module « Ressources du projet » : la bibliothèque des documents du programme, pour la coordination, les agences
des Nations unies, le MINADER et les autres institutions (voir `core/modules.py` et docs/MODULES.md)."""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "ressources", _("Ressources du projet"),
    _("Document de projet, évaluations des coopératives, fiches d'information, rapports et articles : la coordination les ajoute, les agences en proposent, la coordination valide."),
    "document", setting="ressources", order=90, urls="resources.urls",
    audience=_("Coordination, agences des Nations unies, MINADER"),
    nav=(NavEntry("ressources", _("Ressources du projet"), "document", "resources:library", order=45, group="suivi",
                  allowed="resources.rules.can_view", badge="resources.services.pending_count"),),
    media={"ressources": "resources.media.resource_visible"},
    hooks={"todo": "resources.todo.for_user", "demo_reset": "resources.demo.reset", "demo_finish": "resources.demo.load"},
)
