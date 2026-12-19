"""Un envoi fait sans réseau est gardé sur le téléphone, puis part au retour du réseau, une seule fois et
seulement sous le compte qui l'a rempli."""
import re
import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from core.once import OTHER_ACCOUNT
from stock.models import StockItem, StockMovement

KEY = str(uuid.uuid4())
ENTRY = "/stocks/ESP/entree/ajouter/"
ACCOUNT_FIELD = re.compile(r'name="envoi_compte" value="(\d*)"')


def account(username):
    return get_user_model().objects.get(username=username)


class KeptPageTests(TestCase):
    def test_the_kept_page_opens_without_an_account_and_says_nothing_is_lost(self):
        response = self.client.get("/hors-ligne/envoi-garde/")

        self.assertContains(response, "Envoi gardé sur ce téléphone")
        self.assertContains(response, "Votre saisie n'est pas perdue")
        self.assertContains(response, "data-back")

    def test_the_service_worker_keeps_the_page_ready_and_knows_the_login_address(self):
        source = self.client.get("/sw.js").content.decode()

        self.assertIn('"/hors-ligne/envoi-garde/"', source.split("var PRECACHE = ", 1)[1].split(";", 1)[0])
        self.assertIn('var KEPT_URL = "/hors-ligne/envoi-garde/";', source)
        self.assertIn('var LOGIN_PATH = "/connexion/";', source)
        self.assertNotIn("__", source.split("var LOGIN_PATH", 1)[1].split("\n", 1)[0])

    def test_the_offline_pages_are_kept_without_the_account_cookies(self):
        install = self.client.get("/sw.js").content.decode().split('addEventListener("install"', 1)[1].split("});", 1)[0]

        self.assertIn('credentials: "omit"', install)  # mêmes pour tous : ni nom, ni menu, ni calcul du compte

    def test_the_service_worker_only_takes_form_posts_of_the_application(self):
        source = self.client.get("/sw.js").content.decode()

        self.assertIn('request.method === "POST" && request.mode === "navigate"', source)
        self.assertIn("!neverCached(target)", source)


@override_settings(DEMO_MODE=True)
class OutboxTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.paddy = StockItem.objects.get(code="riz_paddy")

    def entry(self, sent_by):
        data = {"item": self.paddy.pk, "day": "2027-04-19", "reason": "Apport des membres", "quantity": "500",
                "document": "Cahier de magasin p. 12", "envoi": KEY, "envoi_compte": str(sent_by.pk)}
        return self.client.post(ENTRY, data)

    def test_each_page_of_an_account_carries_the_outbox_banner_hidden(self):
        coop = account("coop.esp")
        self.client.force_login(coop)

        response = self.client.get("/ma-cooperative/")

        self.assertContains(response, f'data-outbox data-account="{coop.pk}" hidden')

    def test_the_login_page_has_no_outbox_banner(self):
        self.assertNotContains(self.client.get("/connexion/"), "data-outbox")

    def test_every_saving_form_says_which_account_filled_it(self):
        coop = account("coop.esp")
        self.client.force_login(coop)

        accounts = ACCOUNT_FIELD.findall(self.client.get(ENTRY).content.decode())

        self.assertEqual(accounts, [str(coop.pk)])

    def test_an_entry_filled_by_another_account_is_refused_and_not_recorded(self):
        before = StockMovement.objects.count()
        self.client.force_login(account("coop.esp"))

        response = self.entry(sent_by=account("membre.esp"))

        self.assertEqual(response.status_code, 400)
        self.assertIn(OTHER_ACCOUNT, response.content.decode())
        self.assertEqual(StockMovement.objects.count(), before)

    def test_an_entry_kept_then_sent_twice_by_its_account_is_recorded_once(self):
        coop = account("coop.esp")
        before = StockMovement.objects.count()
        self.client.force_login(coop)

        first = self.entry(sent_by=coop)
        again = self.entry(sent_by=coop)

        self.assertEqual((first.status_code, again.status_code), (302, 302))
        self.assertEqual(StockMovement.objects.count(), before + 1)
