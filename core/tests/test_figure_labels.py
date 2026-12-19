"""Recette avant la production : un chiffre clé s'accorde avec son nombre.

Le premier jour d'un vrai déploiement, une coopérative n'a souvent qu'un article en stock ou un seul plan chargé :
on lit « 1 article suivi », pas « 1 articles suivis ». En français, 0 et 1 prennent le singulier."""
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from core.models import UserProfile
from plans import services as plan_services
from plans.models import Commitment, Cooperative, Market, Partner, Plan
from prices import services as price_services
from prices.models import PriceProduct
from stock import services as stock_services
from stock.models import StockItem, StockMovement


def labels(summary) -> list[str]:
    return [figure.label for figure in summary.figures]


class OneOfEachTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        partner = Partner.objects.create(code="A", name="Partenaire A")
        cls.coop = Cooperative.objects.create(code="UNE", name="Unique", sector="riz", partner=partner,
                                              members=30, women_members=10)
        plan = Plan.objects.create(cooperative=cls.coop, year=2026)
        Commitment.objects.create(code="UNE-01", plan=plan, domain="production", text="Produire 5 t de paddy",
                                  due_date=date(2026, 12, 31))
        item = StockItem.objects.create(code="riz_paddy", label="Riz paddy", unit="kg")
        StockMovement.objects.create(kobo_id=1, cooperative=cls.coop, item=item, day=date(2026, 12, 1),
                                     kind="entree", reason="Apport des membres", quantity=Decimal("2500"))
        Market.objects.create(code="YAG", name="Yagoua")
        PriceProduct.objects.create(code="riz_paddy", label="Riz paddy", unit="FCFA/kg")
        cls.admin = get_user_model().objects.create_superuser("admin.une")
        UserProfile.objects.create(user=cls.admin, role="admin")

    def test_one_stock_item_in_the_cooperative_reads_singular(self):
        self.assertEqual(labels(stock_services.coop_summary(self.coop))[0], "article suivi")

    def test_one_stock_in_one_cooperative_reads_singular_on_the_home_page(self):
        self.assertEqual(labels(stock_services.home_summary(self.admin))[:2], ["stock suivi", "coopérative"])

    def test_one_commitment_reads_singular(self):
        self.assertIn("engagement", labels(plan_services.coop_summary(self.coop)))
        self.assertEqual(labels(plan_services.home_summary(self.admin))[:2], ["plan chargé", "engagement"])

    def test_one_market_and_one_product_read_singular(self):
        self.assertEqual(labels(price_services.home_summary(self.admin))[:2], ["marché suivi", "produit"])

    def test_two_stays_plural(self):
        StockItem.objects.create(code="mais", label="Maïs grain", unit="kg")
        StockMovement.objects.create(kobo_id=2, cooperative=self.coop, item=StockItem.objects.get(code="mais"),
                                     day=date(2026, 12, 2), kind="entree", reason="Achat", quantity=Decimal("100"))
        self.assertEqual(labels(stock_services.coop_summary(self.coop))[0], "articles suivis")
