"""Le courriel du lundi : il résume les plans d'engagement aux équipes et aux agences."""
from core.modules import ModuleSpec

MODULE = ModuleSpec(
    "courriel", "Courriel du lundi", "Résumé hebdomadaire envoyé aux équipes et aux agences.", "message",
    order=30, urls="digest.urls", listed=False,
    hooks={"demo_reset": "digest.demo.reset", "demo_finish": "digest.demo.finish"},
)
