"""L'application reste légère sur un réseau 3G (compression, fichiers gardés, première ouverture)."""
import gzip
import json
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.http import HttpResponseNotFound
from django.templatetags.static import static
from django.test import RequestFactory, TestCase, override_settings
from whitenoise.middleware import WhiteNoiseMiddleware

from core import brand, pwa
from core.testing import close_response


def hashed_storages() -> dict:
    return {**settings.STORAGES, "staticfiles": {"BACKEND": settings.HASHED_STATIC_STORAGE}}


class CompressionTests(TestCase):
    def test_pages_are_compressed_for_browsers_that_accept_gzip(self):
        response = self.client.get("/connexion/", HTTP_ACCEPT_ENCODING="gzip")

        self.assertEqual(response.headers.get("Content-Encoding"), "gzip")
        self.assertIn("Se connecter", gzip.decompress(response.content).decode())

    def test_pages_stay_plain_for_clients_that_do_not_accept_gzip(self):
        response = self.client.get("/connexion/")

        self.assertIsNone(response.headers.get("Content-Encoding"))
        self.assertContains(response, "Se connecter")

    def test_images_are_not_compressed_a_second_time(self):
        response = self.client.get("/static/icons/pwa-192.png", HTTP_ACCEPT_ENCODING="gzip")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.headers.get("Content-Encoding"))


class StaticFilesTests(TestCase):
    def test_collected_files_are_hashed_compressed_and_kept_for_a_year(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(STATIC_ROOT=folder, STORAGES=hashed_storages()):
            call_command("collectstatic", interactive=False, verbosity=0, ignore_patterns=["admin"])
            url = static("css/app.css")
            middleware = WhiteNoiseMiddleware(lambda request: HttpResponseNotFound())
            response = middleware(RequestFactory().get("/" + url.lstrip("/"), HTTP_ACCEPT_ENCODING="gzip"))
            close_response(response)

        self.assertRegex(url, r"static/css/app\.[0-9a-f]{12}\.css$")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Content-Encoding"), "gzip")
        self.assertIn("immutable", response.headers["Cache-Control"])
        self.assertIn("max-age=315360000", response.headers["Cache-Control"])

    def test_pages_still_open_when_the_files_were_never_collected(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(STATIC_ROOT=folder, STORAGES=hashed_storages()):
            url = static("css/app.css")
            response = self.client.get("/connexion/")

        self.assertTrue(url.endswith("static/css/app.css"), url)
        self.assertEqual(response.status_code, 200)


class WeightBudgetTests(TestCase):
    """Budget de poids, avec les données de démonstration : une page compressée reste sous quelques kilo-octets.
    Si un test échoue après un ajout, allégez la page (liste plus courte, détail sur une autre page) plutôt que
    de relever le budget : sur un réseau 3G faible, 10 Ko demandent déjà une demi-seconde."""

    PHONE_PAGE_KB = 10
    TEAM_PAGE_KB = 15
    PHONE_PAGES = ("/ma-cooperative/", "/ma-cooperative/plan/", "/ma-cooperative/stock/", "/ma-cooperative/prix/",
                   "/ma-cooperative/conseils/", "/ma-cooperative/alertes/", "/stocks/ESP/entree/ajouter/",
                   "/engagements/ESP-04/", "/ma-cooperative/documents/", "/ma-cooperative/documents/ajouter/")
    TEAM_PAGES = ("/", "/tableau-de-bord/", "/plans/", "/plans/ESP/", "/stocks/", "/prix/", "/sbcc/",
                  "/sbcc/messages/", "/alertes/", "/kobo/validation/", "/synchronisation/")

    @classmethod
    def setUpTestData(cls):
        from core.demo import run_demo_setup

        run_demo_setup(reset=True)

    def weigh(self, username: str, paths: tuple[str, ...], budget_kb: int) -> None:
        from django.contrib.auth import get_user_model

        self.client.force_login(get_user_model().objects.get(username=username))
        for path in paths:
            with self.subTest(page=path):
                response = self.client.get(path, HTTP_ACCEPT_ENCODING="gzip")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers.get("Content-Encoding"), "gzip")
                self.assertLessEqual(len(response.content) / 1024, budget_kb)

    def test_phone_pages_stay_under_the_budget(self):
        self.weigh("coop.esp", self.PHONE_PAGES, self.PHONE_PAGE_KB)

    def test_team_pages_stay_under_the_budget(self):
        self.weigh("suivi.maroua", self.TEAM_PAGES, self.TEAM_PAGE_KB)

    def test_the_first_download_stays_small(self):
        def compressed_kb(name: str) -> float:
            return len(gzip.compress(Path(finders.find(name)).read_bytes(), 6)) / 1024

        def raw_kb(name: str) -> float:
            return Path(finders.find(name)).stat().st_size / 1024

        self.assertLessEqual(compressed_kb("css/app.css"), 20)
        self.assertLessEqual(compressed_kb("js/app.js"), 8)
        fonts = sum(raw_kb(f"fonts/atkinson-hyperlegible-latin-{weight}-normal.woff2") for weight in ("400", "700"))
        self.assertLessEqual(fonts, 40)


class FirstVisitTests(TestCase):
    def test_service_worker_keeps_only_what_the_first_screen_needs(self):
        kept = pwa.precache_urls()

        self.assertIn("/hors-ligne/", kept)
        self.assertEqual(len([url for url in kept if "css/app" in url]), 1)
        self.assertEqual(len([url for url in kept if "js/app" in url]), 1)
        self.assertEqual(len([url for url in kept if "latin-400" in url or "latin-700" in url]), 2)
        heavy = [url for url in kept if "pwa-512" in url or "pwa-192" in url or "latin-ext" in url]
        self.assertEqual(heavy, [])

    def test_service_worker_lists_the_same_files(self):
        body = self.client.get("/sw.js").content.decode()
        line = next(line for line in body.splitlines() if line.startswith("var PRECACHE"))

        self.assertEqual(json.loads(line.split("=", 1)[1].rstrip(";")), pwa.precache_urls())

    def test_french_text_needs_only_the_latin_font_files(self):
        """« œ » figure dans les deux plages de caractères : la dernière déclarée l'emporte. Ce doit être le
        fichier latin, déjà chargé, et non le fichier des alphabets étendus (9 Ko de plus par graisse)."""
        css = Path(finders.find("fonts/fonts.css")).read_text(encoding="utf-8")

        for weight in ("400", "700"):
            with self.subTest(weight=weight):
                self.assertLess(css.index(f"latin-ext-{weight}-normal"), css.index(f"latin-{weight}-normal"))

    def test_tab_icon_is_a_small_file(self):
        response = self.client.get("/connexion/")
        favicon = f"icons/favicon-48{brand.icon_suffix(settings.DEMO_MODE)}.png"  # orange sur le site de test

        self.assertContains(response, 'rel="icon"')
        self.assertContains(response, favicon)
        self.assertLessEqual(Path(finders.find(favicon)).stat().st_size / 1024, 4)
        self.assertNotContains(response, 'rel="icon" type="image/png" href="/static/icons/pwa-192')
