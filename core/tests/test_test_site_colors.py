"""Le site de test en orange, le site de production en bleu : on ne les confond jamais, ni à l'écran, ni sur l'écran
d'accueil du téléphone. Même dessin, mêmes pages : seule la couleur change."""
import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from PIL import Image

from core import brand

CSS = Path(settings.BASE_DIR) / "static" / "css" / "app.css"
ICONS = Path(settings.BASE_DIR) / "static" / "icons"
# Le bleu des Nations unies et ses teintes ; l'ardoise (#3D5A73 et ses gris) reste la couleur neutre des deux sites.
BLUE_FAMILY = ("#009EDB", "#006BA6", "#0B4A6E", "#007DBC", "#E2F2FB", "#BFE1F3", "#CDE8F6", "#D8EBF6", "#A9CFE6",
               "#E6F3FB", "#E3EEF6", "#1D4561")
ORANGE_VARIABLES = ("--un", "--un-strong", "--un-deep", "--un-tint", "--un-ink", "--info-bg", "--info-tx", "--brand",
                    "--un-line", "--un-hover", "--un-on-deep", "--un-on-deep-soft", "--un-on-strong", "--note-bg",
                    "--note-tx")
KAOLIN = "#F2F4F0"  # le fond des pages


def luminance(color: str) -> float:
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4 for value in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_site_rules() -> str:
    """Les déclarations du bloc `body.is-test { … }` qui porte la palette orange."""
    text = CSS.read_text(encoding="utf-8")
    block = re.search(r"body\.is-test\s*\{([^}]*--un-strong[^}]*)\}", text)
    return block.group(1) if block else ""


def variable(rules: str, name: str) -> str:
    found = re.search(rf"{re.escape(name)}:\s*(#[0-9A-Fa-f]{{6}})", rules)
    return found.group(1) if found else ""


def is_orange(rgb) -> bool:
    red, green, blue = rgb[:3]
    return red > 170 and 60 < green < 140 and blue < 60


class PaletteTests(TestCase):
    def test_the_test_site_replaces_every_blue_by_a_readable_orange(self):
        rules = test_site_rules()
        color = {name: variable(rules, name) for name in ORANGE_VARIABLES}

        for name, value in color.items():
            with self.subTest(name=name):
                self.assertTrue(value, f"{name} n'est pas redéfini pour le site de test")
                self.assertNotIn(value.upper(), BLUE_FAMILY)
        self.assertGreaterEqual(contrast(color["--un"], "#FFFFFF"), 3)  # barres et courbes sur fond blanc
        self.assertGreaterEqual(contrast(color["--un-strong"], "#FFFFFF"), 4.5)  # boutons : texte blanc sur l'orange
        self.assertGreaterEqual(contrast(color["--un-strong"], KAOLIN), 4.5)  # liens sur le fond de la page
        self.assertGreaterEqual(contrast(color["--un-deep"], "#FFFFFF"), 7)  # titres et chiffres
        self.assertGreaterEqual(contrast(color["--un-deep"], color["--un-tint"]), 4.5)  # messages d'information
        self.assertGreaterEqual(contrast(color["--un-on-deep"], color["--un-deep"]), 4.5)  # page de connexion
        self.assertGreaterEqual(contrast(color["--un-on-deep-soft"], color["--un-deep"]), 4.5)
        self.assertGreaterEqual(contrast(color["--un-on-strong"], color["--un-strong"]), 4.5)  # en-tête du téléphone
        self.assertGreaterEqual(contrast(color["--note-tx"], color["--note-bg"]), 4.5)  # envois gardés hors réseau

    def test_no_blue_is_written_outside_the_two_palettes(self):
        """Un bleu écrit en dur resterait bleu sur le site de test : chaque bleu passe par une variable."""
        text = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
        text = re.sub(r":root\s*\{[^}]*\}", "", text)
        text = re.sub(r"body\.is-test[^{]*\{[^}]*\}", "", text)

        for value in BLUE_FAMILY:
            with self.subTest(value=value):
                self.assertNotIn(value.lower(), text.lower())

    def test_the_blue_written_in_drawings_turns_orange_on_the_test_site(self):
        text = CSS.read_text(encoding="utf-8")

        for value in ("#009EDB", "#0B4A6E", "#007DBC"):  # graphiques, chiffres et logo dessinés en SVG, code QR
            with self.subTest(value=value):
                self.assertRegex(text, rf'body\.is-test \[fill="{value}" i\]')
        self.assertRegex(text, r'body\.is-test \[stroke="#009EDB" i\]')


@override_settings(DEMO_MODE=True)
class TestSiteTests(TestCase):
    def test_pages_the_phone_bar_and_the_installed_app_are_orange(self):
        page = self.client.get("/connexion/")
        manifest = self.client.get("/manifest.webmanifest").json()

        self.assertContains(page, 'class="is-test')
        self.assertContains(page, f'<meta name="theme-color" content="{brand.theme_color(True)}">')
        self.assertContains(page, "icons/favicon-48-test.png")
        self.assertContains(page, "icons/apple-touch-icon-test.png")
        self.assertEqual(manifest["theme_color"], brand.theme_color(True))
        self.assertTrue(all(icon["src"].endswith("-test.png") for icon in manifest["icons"]), manifest["icons"])


@override_settings(DEMO_MODE=False)
class ProductionSiteTests(TestCase):
    def test_production_keeps_its_blue(self):
        page = self.client.get("/connexion/")
        manifest = self.client.get("/manifest.webmanifest").json()

        self.assertNotContains(page, 'class="is-test')
        self.assertContains(page, '<meta name="theme-color" content="#006BA6">')
        self.assertContains(page, "icons/favicon-48.png")
        self.assertNotContains(page, "-test.png")
        self.assertEqual(manifest["theme_color"], "#006BA6")
        self.assertFalse(any(icon["src"].endswith("-test.png") for icon in manifest["icons"]))


class IconTests(TestCase):
    def test_each_phone_icon_has_an_orange_twin_for_the_test_site(self):
        for name in ("pwa-192", "pwa-512", "pwa-maskable-512", "apple-touch-icon", "favicon-48"):
            with self.subTest(name=name):
                blue = Image.open(ICONS / f"{name}.png").convert("RGBA")
                orange = Image.open(ICONS / f"{name}-test.png").convert("RGBA")
                corner = (blue.width // 16, blue.height // 2)  # dans le fond, hors des cercles

                self.assertEqual(orange.size, blue.size)
                self.assertTrue(is_orange(orange.getpixel(corner)), orange.getpixel(corner))
                self.assertFalse(is_orange(blue.getpixel(corner)), blue.getpixel(corner))

    def test_the_logo_drawing_is_the_same_in_both_colours(self):
        blue, orange = brand.png(64), brand.png(64, color=brand.ORANGE)

        self.assertEqual(blue.getpixel((32, 32)), orange.getpixel((32, 32)))  # le point blanc du centre
        self.assertNotEqual(blue.getpixel((6, 32)), orange.getpixel((6, 32)))  # le fond
