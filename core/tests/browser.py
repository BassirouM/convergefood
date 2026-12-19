"""Base des tests dans un vrai navigateur (le Chromium de Playwright, rangé dans .venv) : téléphone de 375 px,
compte déjà connecté. Les tests sont passés si Playwright ou son navigateur ne sont pas installés
(voir outils/captures.py pour les installer)."""
import os
from unittest import SkipTest

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings

from core.demo import run_demo_setup

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")  # navigateur rangé dans .venv, rien ailleurs sur l'ordinateur
WAIT_MS = 15000


@override_settings(DEMO_MODE=True)
class BrowserTestCase(StaticLiveServerTestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as error:
            raise SkipTest("Playwright n'est pas installé.") from error
        super().setUpClass()
        os.environ["DJANGO_ALLOW_ASYNC_UNSAFE"] = "true"  # la boucle de Playwright tourne dans ce fil
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch()
        except Exception as error:  # navigateur absent de .venv
            cls.playwright.stop()
            os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
            super().tearDownClass()
            raise SkipTest(f"Chromium de Playwright absent : {error}") from error

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        os.environ.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
        super().tearDownClass()

    def setUp(self):
        run_demo_setup(reset=True)
        self.context = self.browser.new_context(viewport={"width": 375, "height": 812}, locale="fr-FR")
        self.context.set_default_timeout(WAIT_MS)
        self.addCleanup(self.context.close)

    def open_as(self, username: str, path: str):
        self.client.force_login(get_user_model().objects.get(username=username))
        cookie = settings.SESSION_COOKIE_NAME
        self.context.add_cookies([{"name": cookie, "value": self.client.cookies[cookie].value,
                                   "url": self.live_server_url}])
        page = self.context.new_page()
        page.goto(self.live_server_url + path)
        return page
