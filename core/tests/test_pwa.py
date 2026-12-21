"""Application installable (manifeste, service worker, page hors ligne, icônes)."""
import json
import tempfile
from pathlib import Path

from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image

from core import brand, pwa

KEPT_IN_ADVANCE = ("/hors-ligne/", "/hors-ligne/envoi-garde/")


class PwaTests(TestCase):
    @override_settings(DEMO_MODE=False)
    def test_manifest(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        data = json.loads(response.content)
        expected = {"name": "ConvergeFood", "short_name": "ConvergeFood", "start_url": "/",
                    "scope": "/", "display": "standalone", "background_color": "#F2F4F0", "theme_color": "#006BA6",
                    "lang": "fr"}
        self.assertEqual({key: data[key] for key in expected}, expected)
        icons = {(icon["sizes"], icon.get("purpose", "any")) for icon in data["icons"]}
        self.assertTrue({("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= icons)

    def test_service_worker(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/javascript; charset=utf-8")
        self.assertEqual(response["Service-Worker-Allowed"], "/")
        self.assertIn("no-cache", response["Cache-Control"])
        body = response.content.decode()
        self.assertIn(settings.APP_VERSION, body)
        self.assertIn('"/hors-ligne/"', body)
        for never in ("/admin/", "/kobo-mock/", "/demo/"):
            self.assertIn(never, body)
        self.assertNotIn("__PRECACHE__", body)

    def test_service_worker_is_not_downloaded_again_while_unchanged(self):
        first = self.client.get("/sw.js")
        unchanged = self.client.get("/sw.js", HTTP_IF_NONE_MATCH=first["ETag"])
        with override_settings(APP_VERSION="9.9.9"):
            new_version = self.client.get("/sw.js", HTTP_IF_NONE_MATCH=first["ETag"])
        self.assertEqual((unchanged.status_code, new_version.status_code), (304, 200))

    def test_offline_page_needs_no_login(self):
        response = self.client.get("/hors-ligne/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Vous êtes hors ligne")

    def test_pages_kept_in_advance_carry_the_slogan_of_the_programme(self):
        for url in KEPT_IN_ADVANCE:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, f'<div class="coop-sub">{brand.SLOGAN}</div>', html=True)
                self.assertNotContains(response, "Adamaoua")

    def test_the_version_covers_every_template_of_the_pages_kept_in_advance(self):
        """Sinon un téléphone qui a déjà l'application garderait l'ancienne page après une mise à jour."""
        for url in KEPT_IN_ADVANCE:
            with self.subTest(url=url):
                used = {template.name for template in self.client.get(url).templates if template.name}

                self.assertLessEqual(used, set(pwa.PRECACHED_TEMPLATES))

    def test_the_version_changes_when_a_page_kept_in_advance_changes(self):
        before = pwa._digest()

        with mock.patch("core.pwa._template_sources", return_value=["<p>nouvelle page hors ligne</p>"]):
            after = pwa._digest()

        self.assertNotEqual(before, after)

    def test_icons_exist_with_the_right_sizes(self):
        folder = Path(settings.BASE_DIR) / "static" / "icons"
        for name, size in (("pwa-192.png", 192), ("pwa-512.png", 512), ("pwa-maskable-512.png", 512)):
            with self.subTest(name=name), Image.open(folder / name) as image:
                self.assertEqual(image.size, (size, size))

    def test_make_pwa_icons_command(self):
        with tempfile.TemporaryDirectory() as folder:
            call_command("make_pwa_icons", dossier=folder, verbosity=0)
            names = sorted(path.name for path in Path(folder).glob("*.png"))
            blue = ["apple-touch-icon.png", "favicon-48.png", "pwa-192.png", "pwa-512.png", "pwa-maskable-512.png"]
            orange = [name.replace(".png", "-test.png") for name in blue]  # le site de test
            self.assertEqual(names, sorted(blue + orange))
            with Image.open(Path(folder) / "apple-touch-icon.png") as image:
                self.assertEqual(image.size, (180, 180))
