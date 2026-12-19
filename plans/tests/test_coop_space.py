"""Espace coopérative mobile (/ma-cooperative/)."""
import html
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils.html import strip_tags

from core.demo import run_demo_setup

MEDIA = tempfile.mkdtemp(prefix="cf-coop-tests-")


def page_text(response) -> str:
    return " ".join(html.unescape(strip_tags(response.content.decode())).split())


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class CoopSpaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def login(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    def test_cooperative_home_shows_its_plan(self):
        self.login("coop.esp")
        response = self.client.get("/ma-cooperative/plan/")
        self.assertEqual(response.status_code, 200)
        text = page_text(response)
        for fragment in ("Coopérative Espoir", "Yagoua, riz", "38 %", "3 sur 8 réalisés", "En retard de 19 jours",
                         "6,5 t sur 10 t"):
            self.assertIn(fragment, text)
        self.assertTemplateUsed(response, "base_mobile.html")

    def test_sector_comparison_is_anonymous(self):
        self.login("coop.esp")
        response = self.client.get("/ma-cooperative/plan/")
        comparison = response.context["comparison"]
        self.assertEqual(comparison["count"], 6)  # six coopératives de la filière riz
        text = page_text(response)
        self.assertIn("Moyenne des 6 coopératives de la filière riz", text)
        for other in ("Harmonie", "Unité", "Renouveau", "Progrès", "Avenir"):
            self.assertNotIn(other, text)

    def test_latest_visits_section(self):
        self.login("coop.esp")
        response = self.client.get("/ma-cooperative/plan/")
        visits = response.context["visits"]
        self.assertLessEqual(len(visits), 3)
        self.assertEqual([visit.visit_date for visit in visits], sorted((visit.visit_date for visit in visits), reverse=True))
        self.assertContains(response, 'href="/plans/ESP/visites/"')

    def test_tab_bar_and_install_help(self):
        self.login("coop.esp")
        response = self.client.get("/ma-cooperative/")
        self.assertContains(response, 'class="tabbar"')
        self.assertContains(response, "Mon plan")
        self.assertContains(response, "data-install")
        self.assertContains(response, "Sur l'écran d'accueil")  # aide iPhone

    def test_other_accounts_are_sent_to_the_dashboard(self):
        for username in ("suivi.maroua", "lecteur", "agent.b"):
            with self.subTest(username=username):
                self.login(username)
                self.assertRedirects(self.client.get("/ma-cooperative/"), "/tableau-de-bord/")

    def test_home_sends_cooperatives_to_their_space(self):
        self.login("coop.lum")
        self.assertRedirects(self.client.get("/"), "/ma-cooperative/")

    def test_commitment_detail_links_back_to_the_space(self):
        self.login("coop.esp")
        response = self.client.get("/engagements/ESP-07/")
        self.assertContains(response, 'class="backlink" href="/ma-cooperative/plan/"')
