"""Un envoi de formulaire n'est enregistré qu'une fois, même reçu deux fois (double appui, renvoi du navigateur
après une coupure du réseau)."""
import re
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from core.demo import run_demo_setup
from core.models import SubmissionKey
from stock.models import StockItem, StockMovement

NBSP = "\u00a0"
KEY = str(uuid.uuid4())
OTHER_KEY = str(uuid.uuid4())
ENTRY = "/stocks/ESP/entree/ajouter/"
NUMBER = re.compile(r'name="envoi" value="([0-9a-f-]{36})"')


def account(username):
    return get_user_model().objects.get(username=username)


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class SingleSubmissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.paddy = StockItem.objects.get(code="riz_paddy")

    def setUp(self):
        self.client.force_login(account("coop.esp"))

    def entry(self, key=KEY, quantity="500", follow=False):
        data = {"item": self.paddy.pk, "day": "2027-04-19", "reason": "Apport des membres", "quantity": quantity,
                "document": "Cahier de magasin p. 12"}
        if key:
            data["envoi"] = key
        return self.client.post(ENTRY, data, follow=follow)

    def test_the_same_sending_received_twice_is_recorded_once(self):
        before = StockMovement.objects.count()
        self.entry()

        response = self.entry(follow=True)

        self.assertEqual(StockMovement.objects.count(), before + 1)
        self.assertEqual(response.redirect_chain[0][0], "/ma-cooperative/stock/")
        self.assertContains(response, f"Cet envoi était déjà arrivé{NBSP}: il n&#x27;a été enregistré qu&#x27;une fois.")

    def test_two_sendings_make_two_records(self):
        before = StockMovement.objects.count()

        self.entry(key=KEY)
        self.entry(key=OTHER_KEY)

        self.assertEqual(StockMovement.objects.count(), before + 2)

    def test_a_form_sent_back_with_errors_frees_its_number(self):
        before = StockMovement.objects.count()
        self.assertEqual(self.entry(quantity="-5").status_code, 200)

        self.entry(quantity="500")

        self.assertEqual(StockMovement.objects.count(), before + 1)

    def test_a_sending_without_number_works_as_before(self):
        before = StockMovement.objects.count()

        self.entry(key="")
        self.entry(key="")

        self.assertEqual(StockMovement.objects.count(), before + 2)
        self.assertFalse(SubmissionKey.objects.exists())

    def test_a_malformed_number_is_ignored(self):
        before = StockMovement.objects.count()

        self.entry(key="pas-un-numero")

        self.assertEqual(StockMovement.objects.count(), before + 1)
        self.assertFalse(SubmissionKey.objects.exists())

    def test_a_sending_still_being_recorded_is_not_recorded_twice(self):
        SubmissionKey.objects.create(key=KEY, user=account("coop.esp"), path=ENTRY)  # le premier envoi n'a pas fini
        before = StockMovement.objects.count()

        response = self.entry(follow=True)

        self.assertEqual(StockMovement.objects.count(), before)
        self.assertContains(response, "Cet envoi est en cours d&#x27;enregistrement.")

    def test_the_number_of_another_account_is_refused(self):
        self.entry()
        self.client.force_login(account("suivi.maroua"))
        before = StockMovement.objects.count()

        response = self.entry()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(StockMovement.objects.count(), before)

    def test_numbers_older_than_a_week_are_forgotten(self):
        SubmissionKey.objects.create(key=OTHER_KEY, user=account("coop.esp"), path=ENTRY)
        SubmissionKey.objects.update(created_at=timezone.now() - timedelta(days=8))

        self.entry()

        self.assertEqual(list(SubmissionKey.objects.values_list("key", flat=True)), [KEY])

    def test_each_display_of_a_form_gets_a_new_number(self):
        first = NUMBER.search(self.client.get(ENTRY).content.decode()).group(1)
        second = NUMBER.search(self.client.get(ENTRY).content.decode()).group(1)

        self.assertNotEqual(first, second)

    def test_every_form_that_saves_carries_a_number(self):
        from registry.models import SheetUpdate

        SheetUpdate.objects.filter(status=SheetUpdate.PENDING).delete()  # sinon la fiche attend le PAM et ne s'ouvre pas
        pages = {
            "coop.esp": [ENTRY, "/ma-cooperative/fiche/", "/ma-cooperative/documents/ajouter/",
                         "/engagements/ESP-06/declarer/"],
            "suivi.maroua": ["/kobo/simulation/", "/sbcc/ajouter/", "/prix/saisir/", "/prix/importer/"],
            "admin": ["/acces/ajouter/", "/cooperatives/ESP/documents/ajouter/"],  # dépôt réservé au super administrateur
        }
        for username, urls in pages.items():
            self.client.force_login(account(username))
            for url in urls:
                with self.subTest(url=url):
                    self.assertRegex(self.client.get(url).content.decode(), NUMBER)
