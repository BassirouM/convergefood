"""Deux sites en ligne : celui de démonstration porte la mention « Site de test », celui de production jamais.

La mention est en tête de chaque page, au début du titre de l'onglet et dans le nom de l'application installée :
on ne confond pas les deux sites, ni dans le navigateur ni sur l'écran d'accueil d'un téléphone."""
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

MARK = '<p class="test-site">'


class TestSiteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("admin.essai", "admin@example.org", None)

    def test_the_sign_in_page_says_it_is_a_test_site(self):
        response = self.client.get("/connexion/")
        self.assertContains(response, MARK, count=1)
        self.assertContains(response, "<b>Site de test</b>")

    def test_every_page_carries_the_mark_once_signed_in(self):
        self.client.force_login(self.admin)
        for url in ("/", "/modules/"):
            with self.subTest(page=url):
                self.assertContains(self.client.get(url), MARK, count=1)

    def test_the_browser_tab_starts_with_the_mark(self):
        self.assertContains(self.client.get("/connexion/"),
                            "<title>Site de test&nbsp;: Connexion – ConvergeFood</title>")

    def test_the_installed_application_is_named_as_a_test(self):
        data = json.loads(self.client.get("/manifest.webmanifest").content)
        self.assertEqual((data["name"], data["short_name"]), ("ConvergeFood (site de test)", "Test ConvergeFood"))
        self.assertContains(self.client.get("/connexion/"),
                            '<meta name="apple-mobile-web-app-title" content="Test ConvergeFood">')

    def test_the_full_height_screens_leave_room_for_the_mark(self):
        """Sans cela, la page de connexion dépasse l'écran de la hauteur de la mention."""
        self.assertContains(self.client.get("/connexion/"), '<body class="is-test ')
        css = (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text(encoding="utf-8")
        self.assertIn("body.is-test { --test-site:", css)
        for screen in (".auth {", ".auth-split {", ".m-shell {"):
            with self.subTest(ecran=screen):
                rule = css[css.index("\n" + screen):].split("}", 1)[0]
                self.assertIn("min-height: calc(100vh - var(--test-site))", rule)


@override_settings(DEMO_MODE=False)
class ProductionSiteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("admin.essai", "admin@example.org", None)

    def test_no_page_carries_the_mark(self):
        pages = [self.client.get("/connexion/")]
        self.client.force_login(self.admin)
        pages += [self.client.get("/"), self.client.get("/modules/")]
        for response in pages:
            with self.subTest(page=response.request["PATH_INFO"]):
                self.assertNotContains(response, "Site de test")
                self.assertNotContains(response, "test-site")
                self.assertNotContains(response, "is-test")

    def test_the_browser_tab_and_the_application_keep_the_plain_name(self):
        response = self.client.get("/connexion/")
        self.assertContains(response, "<title>Connexion – ConvergeFood</title>")
        self.assertContains(response, '<meta name="apple-mobile-web-app-title" content="ConvergeFood">')
        data = json.loads(self.client.get("/manifest.webmanifest").content)
        self.assertEqual((data["name"], data["short_name"]), ("ConvergeFood", "ConvergeFood"))
