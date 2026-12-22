"""Le courriel du lundi : il résume les plans d'engagement aux équipes et aux agences."""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec

MODULE = ModuleSpec(
    "courriel", _("Courriel du lundi"), _("Résumé hebdomadaire envoyé aux équipes et aux agences."), "message",
    order=30, urls="digest.urls", listed=False,
    hooks={"demo_reset": "digest.demo.reset", "demo_finish": "digest.demo.finish"},
)
