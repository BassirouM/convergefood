"""Le socle : l'accueil, les comptes, les droits et le partage. Toujours actif."""
from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "socle", "Socle de la plateforme", "Accueil, comptes, droits, partage et réglages.", "accueil",
    order=0, urls="core.urls", listed=False,
    nav=(NavEntry("home", "Accueil", "accueil", "core:home", order=10, prefixes=("/modules/",), group="suivi"),),
)
