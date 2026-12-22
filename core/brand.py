"""Le logo ConvergeFood : cinq cercles blancs qui se croisent autour d'un point, sur un carré bleu (orange sur le
site de test).

On peut y lire les partenaires qui convergent vers la coopérative. Un seul dessin pour tout : le SVG de l'en-tête,
des pages de connexion et de la fiche de stock (`{% brand_mark %}`), et les icônes PNG du téléphone
(`python manage.py make_pwa_icons`)."""
from __future__ import annotations

import math

from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext, gettext_noop

BLUE = "#007DBC"
# Le site de test est orange, le site de production bleu : on ne les confond ni à l'écran ni sur l'écran d'accueil
# du téléphone. Même dessin ; la feuille de style fait le reste (`body.is-test` dans static/css/app.css).
ORANGE = "#D0600A"
THEME_BLUE, THEME_ORANGE = "#006BA6", "#AD5200"  # barre d'état du téléphone : fonds à texte blanc (contraste AA)
TEST_ICON_SUFFIX = "-test"  # pwa-192-test.png… : les icônes orange du site de test
# Le slogan du programme, sous le nom sur la page de connexion, dans l'icône installée et en tête des documents.
# Les textes de ce fichier restent en français ; on les traduit à l'affichage (gettext).
SLOGAN = gettext_noop("Agir ensemble, nourrir durablement.")
# Le site de démonstration sert aux essais et aux formations : il le dit en tête de chaque page, au début du titre de
# l'onglet et dans le nom de l'application installée. Le site de production ne porte jamais cette mention.
APP_NAME = "ConvergeFood"
TEST_SITE = gettext_noop("Site de test")
TEST_SITE_USE = gettext_noop("essais et formations")
TEST_APP_NAME = gettext_noop("ConvergeFood (site de test)")
TEST_APP_SHORT_NAME = "Test ConvergeFood"
VIEW = 64  # le dessin tient dans un carré de 64 × 64
CORNER = 14  # arrondi du carré
RING, RADIUS = 12.2, 13.6  # cercle des centres, rayon de chaque cercle : chaque cercle couvre le centre
ANGLES = (-90, -18, 54, 126, 198)  # un cercle en haut, deux sur les côtés, deux en bas
# Épaisseur du trait, opacité du remplissage, opacité du trait, rayon du point central : quand le logo rapetisse,
# le trait s'épaissit et le point grossit, pour rester lisible dans un onglet du navigateur.
STYLES = {"grand": (0.9, 0.075, 0.72, 4.2), "moyen": (1.25, 0.1, 0.85, 5.8), "petit": (1.7, 0.12, 0.92, 7.0)}
SUPERSAMPLING = 8  # les icônes sont dessinées en grand puis réduites : bords lisses


def theme_color(test_site: bool) -> str:
    """La couleur de la barre d'état du téléphone."""
    return THEME_ORANGE if test_site else THEME_BLUE


def icon_suffix(test_site: bool) -> str:
    """Le suffixe des icônes du téléphone : orange sur le site de test, bleues en production."""
    return TEST_ICON_SUFFIX if test_site else ""


def app_names(test_site: bool) -> tuple[str, str]:
    """Nom complet et nom court de l'application installée sur un téléphone, dans la langue de la page."""
    return (gettext(TEST_APP_NAME), TEST_APP_SHORT_NAME) if test_site else (APP_NAME, APP_NAME)


def centers() -> list[tuple[float, float]]:
    half = VIEW / 2
    return [(half + RING * math.cos(math.radians(angle)), half + RING * math.sin(math.radians(angle)))
            for angle in ANGLES]


def svg(css: str = "brand-mark", style: str = "moyen") -> str:
    """Le logo en SVG ; la taille affichée vient de la feuille de style (classe `css`)."""
    stroke, fill, line, dot = STYLES[style]
    half = VIEW / 2
    circles = "".join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{RADIUS}"/>' for x, y in centers())
    return mark_safe(
        f'<svg class="{escape(css)}" viewBox="0 0 {VIEW} {VIEW}" width="{VIEW}" height="{VIEW}" '
        f'aria-hidden="true" focusable="false"><rect width="{VIEW}" height="{VIEW}" rx="{CORNER}" fill="{BLUE}"/>'
        f'<g fill="#fff" fill-opacity="{fill}" stroke="#fff" stroke-opacity="{line}" stroke-width="{stroke}">'
        f'{circles}</g><circle cx="{half:g}" cy="{half:g}" r="{dot}" fill="#fff"/></svg>')


def png(size: int, style: str = "grand", rounded: bool = True, scale: float = 1.0, color: str = BLUE):
    """Le logo en image carrée de `size` pixels. `scale` réduit le dessin dans le carré (zone sûre des icônes
    « maskable », que le téléphone découpe lui-même) ; sans coins arrondis, l'image est opaque."""
    from PIL import Image, ImageDraw

    big = size * SUPERSAMPLING
    unit = big / VIEW * scale
    middle = big / 2
    rgb = tuple(int(color[index:index + 2], 16) for index in (1, 3, 5))
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if rounded:
        draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=round(CORNER * big / VIEW), fill=rgb + (255,))
    else:
        draw.rectangle((0, 0, big, big), fill=rgb + (255,))

    def box(x: float, y: float, radius: float) -> tuple[float, float, float, float]:
        left, top = middle + (x - VIEW / 2 - radius) * unit, middle + (y - VIEW / 2 - radius) * unit
        return left, top, left + 2 * radius * unit, top + 2 * radius * unit

    stroke, fill, line, dot = STYLES[style]
    for x, y in centers():  # chaque cercle sur sa couche : là où ils se croisent, le blanc s'additionne
        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse(box(x, y, RADIUS), fill=(255, 255, 255, round(255 * fill)))
        image = Image.alpha_composite(image, layer)
    for x, y in centers():  # Pillow trace le trait vers l'intérieur : la boîte s'élargit d'un demi-trait
        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse(box(x, y, RADIUS + stroke / 2), outline=(255, 255, 255, round(255 * line)),
                                      width=max(1, round(stroke * unit)))
        image = Image.alpha_composite(image, layer)
    ImageDraw.Draw(image).ellipse(box(VIEW / 2, VIEW / 2, dot), fill=(255, 255, 255, 255))

    icon = image.resize((size, size), Image.Resampling.LANCZOS)
    return icon if rounded else icon.convert("RGB")
