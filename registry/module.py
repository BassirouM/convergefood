"""Le module « Registre des coopératives » : ce qu'il apporte à la plateforme (voir `core/modules.py`)."""
from django.utils.translation import gettext_lazy as _

from core import permissions as perms
from core.modules import ModuleSpec, NavEntry


def can_open_profile(user, cooperative) -> bool:
    """Le profil et le diagnostic, côté équipes : la coordination, les agences et le MINADER, l'agent du partenaire."""
    return not perms.is_cooperative(user) and perms.can_view_profile(user, cooperative)


def can_open_record(user, cooperative) -> bool:
    """La fiche et les documents d'une coopérative, côté équipes : le PAM et l'agent de son partenaire."""
    return not perms.is_cooperative(user) and perms.can_view_documents(user, cooperative)


MODULE = ModuleSpec(
    "registre", _("Registre des coopératives"),
    _("Fiche de chaque coopérative (membres, femmes, jeunes, terres, magasin, assemblée générale) : l'administrateur de la coopérative la met à jour, la coordination la confirme."),
    "cooperative", setting="registre", order=80, urls="registry.urls", audience=_("Coopératives, agents des partenaires, coordination"),
    nav=(NavEntry("updates", _("Mises à jour"), "verifie", "registry:updates", order=80, group="verifier",
                  allowed="core.permissions.can_view_updates", badge="registry.services.pending_count"),),
    coop_tabs=(NavEntry("coop_home", _("Coopérative"), "cooperative", "registry:coop_home", order=10, prefixes=("/acces/",)),),
    record_tabs=(NavEntry("fiche", _("Fiche et documents"), "cooperative", "registry:cooperative", order=50,
                          allowed="registry.module.can_open_record"),
                 NavEntry("profil", _("Profil et diagnostic"), "tableau-de-bord", "registry:profile", order=55,
                          allowed="registry.module.can_open_profile")),
    media={"documents": "registry.media.document_visible"},
    hooks={"home_summary": "registry.services.home_summary", "todo": "registry.todo.for_user",
           "coop_actions": "registry.todo.coop_actions", "demo_reset": "registry.demo.reset",
           "demo_finish": "registry.demo.finish", "demo_checks": "registry.demo.checks",
           "coverage": "registry.coverage.coverage"},
)
