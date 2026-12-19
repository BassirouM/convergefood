"""Recette avant la production : les listes de référence (articles de stock, produits des prix, marchés,
messages de nutrition, conseils par filière) existent sans la démonstration.

En production, `demo_setup` ne tourne pas : chaque module déclare ses listes (point d'extension `references`),
la commande `charger_referentiels` ajoute ce qui manque sans toucher à ce que le PAM a changé, et le super
administrateur voit dans « À faire » une liste vide, avec un bouton pour la charger."""
import csv
import io
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from core import references
from core.models import UserProfile
from plans.models import Cooperative, Market, Partner
from prices.models import PriceProduct
from sbcc.models import CropAdvice, SbccMessage
from stock.models import StockItem

LISTS = {"marchés": Market, "articles de stock": StockItem,
         "produits des relevés de prix": PriceProduct, "messages de nutrition": SbccMessage,
         "conseils par filière": CropAdvice}


def codes(path: Path, column: str) -> set:
    with open(path, encoding="utf-8", newline="") as handle:
        return {row[column] for row in csv.DictReader(handle, delimiter=";")}


def load(**options) -> str:
    out = io.StringIO()
    call_command("charger_referentiels", stdout=out, **options)
    return out.getvalue()


class ReferenceListsTests(TestCase):
    def test_every_active_module_declares_its_lists(self):
        labels = [reference.label for reference in references.references()]
        self.assertEqual(sorted(labels), sorted(LISTS))

    def test_the_command_fills_an_empty_database(self):
        output = load()
        for label, model in LISTS.items():
            with self.subTest(liste=label):
                self.assertGreater(model.objects.count(), 0)
                self.assertIn(label, output)
        self.assertEqual(StockItem.objects.count(), 10)
        self.assertEqual(PriceProduct.objects.count(), 8)
        self.assertEqual(Market.objects.count(), 6)

    def test_it_adds_only_what_is_missing_and_keeps_the_changes_of_the_pam(self):
        StockItem.objects.create(code="riz_paddy", label="Paddy (libellé du PAM)", unit="kg", position=0)
        load()
        self.assertEqual(StockItem.objects.get(code="riz_paddy").label, "Paddy (libellé du PAM)")
        self.assertEqual(StockItem.objects.count(), 10)

    def test_a_second_run_adds_nothing(self):
        load()
        counts = {label: model.objects.count() for label, model in LISTS.items()}
        output = load()
        self.assertEqual(counts, {label: model.objects.count() for label, model in LISTS.items()})
        self.assertIn("rien à ajouter", output)

    def test_the_production_lists_cover_the_demo_data(self):
        demo = Path(settings.DEMO_DATA_DIR)
        self.assertLessEqual(codes(demo / "articles_stock.csv", "code_article"),
                             codes(settings.BASE_DIR / "stock" / "data" / "articles_stock.csv", "code_article"))
        self.assertLessEqual(codes(demo / "prix_marches_demo.csv", "code_produit"),
                             codes(settings.BASE_DIR / "prices" / "data" / "produits.csv", "code_produit"))
        self.assertLessEqual(codes(demo / "sbcc_messages.csv", "code"),
                             codes(settings.BASE_DIR / "sbcc" / "data" / "messages_sbcc.csv", "code"))


class FirstStartTests(TestCase):
    """Base neuve, comme après `migrate` et `createsuperuser` : le super administrateur est prévenu."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("admin.neuf", "admin@example.org", None)
        cls.suivi = get_user_model().objects.create_user("suivi.neuf")
        UserProfile.objects.create(user=cls.suivi, role="suivi")

    def test_the_super_administrator_is_told_which_lists_are_empty(self):
        self.client.force_login(self.admin)
        response = self.client.get("/")
        self.assertContains(response, "Listes de référence à charger")
        self.assertContains(response, "articles de stock")

    def test_one_button_loads_them_and_the_reminder_goes(self):
        self.client.force_login(self.admin)
        response = self.client.post("/modules/referentiels/", follow=True)
        self.assertContains(response, "Listes de référence chargées")
        self.assertEqual(StockItem.objects.count(), 10)
        self.assertNotContains(self.client.get("/"), "Listes de référence à charger")

    def test_only_the_super_administrator_loads_them(self):
        self.client.force_login(self.suivi)
        self.assertEqual(self.client.post("/modules/referentiels/").status_code, 403)
        self.assertNotContains(self.client.get("/"), "Listes de référence à charger")
        self.assertEqual(StockItem.objects.count(), 0)

    def test_the_modules_page_shows_each_list_and_its_size(self):
        self.client.force_login(self.admin)
        response = self.client.get("/modules/")
        self.assertContains(response, "Charger les listes de référence")
        self.assertContains(response, "Articles de stock")


class NotReadyTests(TestCase):
    """Sans liste, les formulaires disent quoi faire au lieu de s'ouvrir vides (ou d'afficher une page 404)."""

    @classmethod
    def setUpTestData(cls):
        partner = Partner.objects.create(code="A", name="Partenaire A")
        cls.coop = Cooperative.objects.create(code="NEU", name="Nouvelle", sector="riz", partner=partner)
        cls.admin_coop = get_user_model().objects.create_user("coop.neu")
        UserProfile.objects.create(user=cls.admin_coop, role="cooperative", cooperative=cls.coop)
        cls.suivi = get_user_model().objects.create_user("suivi.neuf")
        UserProfile.objects.create(user=cls.suivi, role="suivi")

    def test_stock_entry_without_items_says_the_list_is_not_ready(self):
        self.client.force_login(self.admin_coop)
        response = self.client.get("/stocks/NEU/entree/ajouter/")
        self.assertContains(response, "La liste des articles de stock n'est pas encore chargée")
        self.assertNotContains(response, 'name="item"')

    def test_price_entry_without_markets_or_products_says_the_list_is_not_ready(self):
        self.client.force_login(self.suivi)
        response = self.client.get("/prix/saisir/")
        self.assertContains(response, "n'est pas encore chargée")
        load()
        self.assertContains(self.client.get("/prix/saisir/"), "Enregistrer")
