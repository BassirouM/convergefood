"""Icônes de l'application installable : le logo ConvergeFood (`core/brand.py`), le même que dans l'en-tête.

Cinq cercles blancs qui se croisent autour d'un point, sur le carré bleu ; les mêmes en orange pour le site de test
(`-test.png`). Le trait s'épaissit sur les petites
icônes pour rester lisible dans un onglet du navigateur.
"""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image

from core import brand

# (nom du fichier, taille, coins arrondis, épaisseur du trait, échelle du dessin dans le carré)
ICONS = (
    ("pwa-192.png", 192, True, "grand", 1.0),
    ("pwa-512.png", 512, True, "grand", 1.0),
    # « maskable » : le téléphone découpe lui-même ; le dessin reste dans la zone sûre (cercle de 80 %).
    ("pwa-maskable-512.png", 512, False, "grand", 0.8),
    # iPhone : image carrée et opaque, arrondie par le système.
    ("apple-touch-icon.png", 180, False, "grand", 0.9),
    # Onglet du navigateur : petit fichier, chargé à la première ouverture.
    ("favicon-48.png", 48, True, "petit", 1.0),
)
DRAWING_COLORS = 240  # couleurs du dessin ; la fin de la palette sert au bord adouci des coins arrondis
EDGE_LEVELS = 15  # niveaux de transparence de ce bord


def lighter(image: Image.Image, color: str = brand.BLUE) -> Image.Image:
    """La même image en 256 couleurs, trois à cinq fois plus légère sur un réseau 3G, sans différence visible.

    Les pixels à demi transparents sont ceux du bord des coins arrondis : ils ont tous la couleur du fond."""
    drawing = image.convert("RGB").quantize(colors=DRAWING_COLORS, method=Image.Quantize.MEDIANCUT,
                                             dither=Image.Dither.NONE)
    if image.mode != "RGBA":
        return drawing
    palette = drawing.getpalette()[: DRAWING_COLORS * 3]
    palette += [0, 0, 0] * (DRAWING_COLORS - len(palette) // 3)
    palette += [int(color[index:index + 2], 16) for index in (1, 3, 5)] * EDGE_LEVELS
    alphas = [255] * DRAWING_COLORS + [round(level * 255 / EDGE_LEVELS) for level in range(EDGE_LEVELS)]
    levels = (round(alpha * EDGE_LEVELS / 255) for alpha in image.getchannel("A").get_flattened_data())
    light = Image.new("P", image.size)
    light.putpalette(palette)
    light.putdata([color if level == EDGE_LEVELS else DRAWING_COLORS + level
                   for color, level in zip(drawing.get_flattened_data(), levels)])
    light.info["transparency"] = bytes(alphas)
    return light


class Command(BaseCommand):
    help = "Crée les icônes de l'application installable (192, 512, 512 « maskable », iPhone 180 et onglet 48)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dossier",
            default=str(Path(settings.BASE_DIR) / "static" / "icons"),
            help="Dossier où écrire les images (par défaut : static/icons).",
        )

    def handle(self, *args, **options):
        folder = Path(options["dossier"])
        folder.mkdir(parents=True, exist_ok=True)
        for test_site, color in ((False, brand.BLUE), (True, brand.ORANGE)):  # production en bleu, test en orange
            suffix = brand.icon_suffix(test_site)
            for name, size, rounded, style, scale in ICONS:
                target = folder / name.replace(".png", f"{suffix}.png")
                lighter(brand.png(size, style, rounded, scale, color), color).save(target, format="PNG", optimize=True)
        if options["verbosity"]:
            self.stdout.write(f"{2 * len(ICONS)} icônes écrites dans {folder} (bleues et orange).")
