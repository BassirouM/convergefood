"""Le menu principal tient sur une ligne ; Import passe dans la page Plans, Partager dans le menu du compte."""
import re

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup

MAIN_NAV = re.compile(r'<nav class="mainnav".*?</nav>', re.S)


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class MainMenuTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        self.client.force_login(get_user_model().objects.get(username="suivi.maroua"))

    def main_nav(self, url):
        return MAIN_NAV.search(self.client.get(url).content.decode()).group(0)

    def test_main_menu_keeps_the_modules_and_the_kobo_tools(self):
        nav = self.main_nav("/")
        for href in ("/", "/tableau-de-bord/", "/plans/", "/alertes/", "/stocks/", "/prix/", "/sbcc/",
                     "/mises-a-jour/", "/kobo/simulation/", "/synchronisation/"):
            self.assertIn(f'href="{href}"', nav)
        self.assertNotIn('href="/import/"', nav)
        self.assertNotIn('href="/partager/"', nav)

    def test_import_is_a_button_of_the_plans_page_which_stays_marked(self):
        self.assertContains(self.client.get("/plans/"), 'href="/import/"')
        self.assertIn('href="/plans/" class="on"', self.main_nav("/import/"))

    def test_adding_or_editing_a_content_keeps_contents_marked(self):
        for url in ("/sbcc/conseils/ajouter/", "/sbcc/messages/ajouter/", "/sbcc/messages/NUT-01/modifier/",
                    "/sbcc/conseils/RIZ-01/modifier/"):
            nav = self.main_nav(url)
            self.assertIn('href="/sbcc/contenus/" class="on"', nav, url)
            self.assertNotIn('href="/sbcc/" class="on"', nav, url)
        self.assertIn('href="/sbcc/" class="on"', self.main_nav("/sbcc/messages/"))
        self.client.force_login(get_user_model().objects.get(username="admin.fao"))
        self.assertIn('href="/sbcc/contenus/" class="on"', self.main_nav("/sbcc/conseils/ajouter/"))

    def test_share_is_in_the_account_menu_of_the_pam_team_only(self):
        self.assertContains(self.client.get("/"), 'href="/partager/"')
        self.client.force_login(get_user_model().objects.get(username="agent.b"))
        self.assertNotContains(self.client.get("/"), 'href="/partager/"')
