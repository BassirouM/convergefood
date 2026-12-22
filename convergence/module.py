"""Le module « Convergence » : les interventions qui se rejoignent sur chaque coopérative. Guide : docs/MODULES.md.

Ses colonnes viennent des autres modules (point d'extension `coverage`, voir `core/coverage.py`) : le module
n'a pas de données à lui.
"""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "convergence", _("Convergence"),
    _("Les interventions qui se rejoignent sur chaque coopérative, région par région, et la note de situation."),
    "partager", setting="convergence", order=15, urls="convergence.urls",
    audience=_("Coordination, agences, partenaires"),
    nav=(NavEntry("convergence", _("Convergence"), "partager", "convergence:accueil", order=25, group="suivi",
                  allowed="core.permissions.can_view_modules"),),
)
