"""A2 : chaque module se coupe par le réglage MODULES ; menu, onglets, pages, alertes et conseils suivent."""
from collections import Counter
from pathlib import Path

from django.contrib.auth import get_user_model
from django.conf import settings
from django.test import SimpleTestCase, TestCase, override_settings

from alerts.services import compute_alerts
from core import modules
from core.demo import run_demo_setup
from plans.models import Cooperative
from sbcc.services import advice_for


def user(username):
    return get_user_model().objects.get(username=username)


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class ModuleSwitchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def page(self, username: str, url: str):
        self.client.force_login(user(username))
        return self.client.get(url)

    @override_settings(MODULES=("registre", "alertes", "prix"))
    def test_without_stocks_and_sbcc(self):
        for username, url in (("suivi.maroua", "/stocks/"), ("suivi.maroua", "/sbcc/"), ("suivi.maroua", "/sbcc/ESP/"),
                              ("coop.esp", "/ma-cooperative/stock/"), ("coop.esp", "/ma-cooperative/conseils/")):
            with self.subTest(url=url):
                self.assertEqual(self.page(username, url).status_code, 404)
        home = self.page("suivi.maroua", "/").content.decode()
        self.assertNotIn('href="/stocks/"', home)
        self.assertNotIn('href="/sbcc/"', home)
        coop = self.page("coop.esp", "/ma-cooperative/").content.decode()
        self.assertNotIn('href="/ma-cooperative/stock/"', coop)
        self.assertNotIn('href="/ma-cooperative/conseils/"', coop)
        kinds = Counter(alert.type for alert in compute_alerts(user("suivi.maroua")))
        self.assertNotIn("stock_bas", kinds)
        self.assertEqual(sum(kinds.values()), 14)

    @override_settings(MODULES=("registre", "alertes", "stocks", "sbcc"))
    def test_without_prices(self):
        self.assertEqual(self.page("suivi.maroua", "/prix/").status_code, 404)
        self.assertNotIn("variation_prix", {alert.type for alert in compute_alerts(user("suivi.maroua"))})
        cards = advice_for(Cooperative.objects.get(code="VIC")).now
        self.assertTrue(cards)
        self.assertTrue(all(card.price_url == "" for card in cards))

    @override_settings(MODULES=("registre", "stocks", "prix", "sbcc"))
    def test_without_alerts(self):
        self.assertEqual(self.page("suivi.maroua", "/alertes/").status_code, 404)
        self.assertEqual(self.page("coop.esp", "/ma-cooperative/alertes/").status_code, 404)
        self.assertNotIn('class="bell"', self.page("suivi.maroua", "/").content.decode())

    def test_all_modules_by_default(self):
        home = self.page("suivi.maroua", "/").content.decode()
        for url in ("/alertes/", "/stocks/", "/prix/", "/sbcc/"):
            self.assertIn(f'href="{url}"', home)


class EnvExampleTests(SimpleTestCase):
    """Une installation neuve copie .env.exemple : tous les modules en service doivent y être."""

    def test_env_example_turns_every_module_on(self):
        lines = (Path(settings.BASE_DIR) / ".env.exemple").read_text(encoding="utf-8").splitlines()
        names = tuple(next(line for line in lines if line.startswith("MODULES=")).split("=", 1)[1].split(","))

        with self.settings(MODULES=names):
            switched_off = [module.key for module in modules.installed_modules() if not module.enabled]

        self.assertEqual(switched_off, [])
