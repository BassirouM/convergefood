"""Le logo ConvergeFood : cinq cercles blancs qui se croisent autour d'un point, sur un carré bleu (#007DBC).

Le même dessin sert partout : en-tête, pages de connexion, fiche de stock imprimable et icônes du téléphone."""
import re
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.template import Context, Template
from django.test import TestCase
from PIL import Image

BRAND_BLUE = (0, 125, 188)


def mark_of(html: str) -> str:
    match = re.search(r'<svg class="brand-mark".*?</svg>', html, re.S)
    return match.group(0) if match else ""


class BrandMarkTests(TestCase):
    def test_the_mark_is_five_circles_around_a_dot_on_the_brand_blue(self):
        html = Template("{% load ui %}{% brand_mark %}").render(Context())
        mark = mark_of(html)
        self.assertEqual(mark.count("<circle"), 6)  # cinq cercles et le point du centre
        self.assertIn('fill="#007DBC"', mark)
        self.assertIn('aria-hidden="true"', mark)

    def test_the_sign_in_page_shows_the_mark(self):
        response = self.client.get("/connexion/")
        self.assertEqual(mark_of(response.content.decode()).count("<circle"), 6)

    def test_the_header_shows_the_mark(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin.logo"))
        response = self.client.get("/")
        self.assertEqual(mark_of(response.content.decode()).count("<circle"), 6)


class BrandIconTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.folder = tempfile.TemporaryDirectory()
        call_command("make_pwa_icons", dossier=cls.folder.name, verbosity=0)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()
        super().tearDownClass()

    def pixel(self, name: str, x: int, y: int):
        with Image.open(Path(self.folder.name) / name) as image:
            return image.convert("RGBA").getpixel((x, y))

    def test_the_icon_has_a_white_dot_in_the_middle_of_the_brand_blue(self):
        self.assertEqual(self.pixel("pwa-512.png", 256, 256)[:3], (255, 255, 255))
        self.assertEqual(self.pixel("pwa-512.png", 30, 256)[:3], BRAND_BLUE)

    def test_the_rounded_icon_has_transparent_corners_and_the_maskable_one_fills_the_square(self):
        self.assertEqual(self.pixel("pwa-512.png", 0, 0)[3], 0)
        self.assertEqual(self.pixel("pwa-maskable-512.png", 0, 0)[:3], BRAND_BLUE)
