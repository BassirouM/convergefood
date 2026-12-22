"""Le socle : l'accueil, les comptes, les droits et le partage. Toujours actif."""
from django.utils.translation import gettext_lazy as _

from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "socle", _("Socle de la plateforme"), _("Accueil, comptes, droits, partage et réglages."), "accueil",
    order=0, urls="core.urls", listed=False,
    nav=(NavEntry("home", _("Accueil"), "accueil", "core:home", order=10, prefixes=("/modules/",), group="suivi"),),
)
