"""Le module « Nutrition et SBCC » : ce qu'il apporte à la plateforme (voir `core/modules.py`)."""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec, NavEntry
from kobo.registry import KoboForm

MODULE = ModuleSpec(
    "sbcc", _("Nutrition et SBCC"),
    _("Séances de sensibilisation (femmes, hommes, jeunes), messages à diffuser et conseils du mois pour chaque filière."),
    "sbcc", setting="sbcc", order=70, urls="sbcc.urls", audience=_("Équipe nutrition, partenaires, coopératives"),
    nav=(NavEntry("sbcc", _("Nutrition"), "sbcc", "sbcc:home", order=70, group="activites"),
         NavEntry("contents", _("Contenus"), "message", "sbcc:contents", order=72, group="activites",
                  allowed="core.permissions.can_propose_content", badge="sbcc.todo.badge",
                  # ajouter ou modifier un contenu : la page revient à « Contenus de conseil »
                  prefixes=("/sbcc/messages/ajouter/", "/sbcc/conseils/ajouter/", "/sbcc/messages/*/modifier/",
                            "/sbcc/conseils/*/modifier/")),),
    coop_tabs=(NavEntry("coop_advice", _("Conseils"), "message", "sbcc:coop_tab", order=50, prefixes=("/sbcc/",)),),
    record_tabs=(NavEntry("sbcc", _("Nutrition"), "sbcc", "sbcc:cooperative", order=40),),  # même mot que le menu
    forms=(KoboForm(
        "sbcc", "Séance SBCC", "seance_sbcc", "sbcc", "aDemoSeanceSbcc27",
        "KOBO_MOCK_ASSET_UID_SBCC", "KOBO_ASSET_UID_SBCC", "sbcc.kobo.apply_session", 44_730_000,
        _("Séance de sensibilisation : thème, messages, participants."),
        clear="sbcc.kobo.clear",
        fields=("cooperative", "date_seance", "theme", "type_seance", "animateur", "messages", "lieu", "notes"),
        xlsform="sbcc.kobo.xlsform",
    ),),
    media={"sbcc": "sbcc.media.content_visible"},
    hooks={"demo_reset": "sbcc.demo.reset", "demo_load": "sbcc.demo.load", "demo_checks": "sbcc.demo.checks",
           "demo_finish": "sbcc.demo.finish", "todo": "sbcc.todo.for_user",
           "home_summary": "sbcc.services.home_summary", "coop_summary": "sbcc.services.coop_summary",
           "references": "sbcc.reference.references", "coverage": "sbcc.coverage.coverage"},
)
