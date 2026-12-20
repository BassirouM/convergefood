"""Stocks et fiche de stock, données reçues du formulaire Kobo « Mouvement de stock »."""
from decimal import Decimal
from io import BytesIO

import openpyxl
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from kobo.models import MockSubmission
from kobo.registry import get_form
from kobo.simulation import build_payload
from kobo.sync import CREATED, run_sync
from plans.models import Cooperative
from stock import services
from stock.kobo import reason_code
from stock.models import IN_REASONS, OUT_REASONS, StockItem, StockMovement

NBSP = "\u00a0"


def user(username):
    return get_user_model().objects.get(username=username)


def plain(text: str) -> str:
    return text.replace(NBSP, " ").replace("\u202f", " ")


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class StockTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.esp = Cooperative.objects.get(code="ESP")

    def item(self, code):
        return StockItem.objects.get(code=code)

    def test_movements_come_from_the_kobo_form(self):
        self.assertEqual(StockMovement.objects.count(), 96)
        self.assertEqual(MockSubmission.objects.filter(asset_uid=get_form("stock").mock_uid).count(), 96)
        run = run_sync(form="stock")
        self.assertEqual((run.received, run.created, run.unchanged, run.error_count), (96, 0, 96, 0))

    def test_espoir_balances(self):
        self.assertEqual(services.balance(self.esp, self.item("riz_blanc")), Decimal(3000))
        self.assertEqual(services.balance(self.esp, self.item("riz_paddy")), Decimal(4000))
        self.assertEqual(services.balance(self.esp, self.item("sacs_hermetiques")), Decimal(60))

    def test_exactly_three_low_stocks(self):
        low = [(line.cooperative.code, line.item.code, line.balance, line.threshold)
               for line in services.low_stocks(Cooperative.objects.all())]
        self.assertEqual(sorted(low), [("AVE", "riz_paddy", 350, 1000), ("SOL", "aliment_volaille", 2, 5),
                                       ("UNI", "mais", 250, 800)])

    def test_exit_above_the_balance_is_refused_with_the_spec_message(self):
        message = services.exit_error(self.esp, self.item("riz_blanc"), self.esp_day(15), Decimal(5000))
        self.assertEqual(plain(message), "Sortie impossible : le solde au 15 avril 2027 est de 3 000 kg.")
        self.client.force_login(user("coop.esp"))
        before = StockMovement.objects.count()
        response = self.client.post("/stocks/ESP/sortie/ajouter/", {
            "item": self.item("riz_blanc").pk, "day": "2027-04-15", "reason": "Vente", "quantity": "5000"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Sortie impossible : le solde au 15 avril 2027 est de 3 000 kg.", plain(response.content.decode()))
        self.assertEqual(StockMovement.objects.count(), before)

    def esp_day(self, day):
        from datetime import date
        return date(2027, 4, day)

    def test_exit_cannot_make_a_later_balance_negative(self):
        message = services.exit_error(self.esp, self.item("riz_blanc"), self.esp_day(1), Decimal(4000))
        self.assertIsNotNone(message)

    def test_coop_admin_records_an_entry_that_goes_to_kobo_first(self):
        self.client.force_login(user("coop.esp"))
        kobo_rows = MockSubmission.objects.filter(asset_uid=get_form("stock").mock_uid).count()
        response = self.client.post("/stocks/ESP/entree/ajouter/", {
            "item": self.item("riz_paddy").pk, "day": "2027-04-19", "reason": "Apport des membres",
            "quantity": "500", "document": "Cahier de magasin p. 12"})
        self.assertRedirects(response, "/ma-cooperative/stock/", fetch_redirect_response=False)
        self.assertEqual(MockSubmission.objects.filter(asset_uid=get_form("stock").mock_uid).count(), kobo_rows + 1)
        self.assertEqual(services.balance(self.esp, self.item("riz_paddy")), Decimal(4500))
        movement = StockMovement.objects.latest("kobo_id")
        self.assertEqual((movement.submitted_by, movement.document), ("coop.esp", "Cahier de magasin p. 12"))
        sent = MockSubmission.objects.get(kobo_id=movement.kobo_id).payload
        self.assertEqual((sent["motif"], movement.reason), ("apport_des_membres", "Apport des membres"))  # le code part dans Kobo
        page = self.client.get("/ma-cooperative/stock/")
        self.assertIn("Entrée enregistrée dans Kobo : 500 kg de riz paddy (Apport des membres).",
                      plain(page.content.decode()))

    def test_a_reason_has_a_code_without_space_or_accent_for_kobo(self):
        self.assertEqual(reason_code("Livraison aux cantines scolaires (PAM)"), "livraison_aux_cantines_scolaires_pam")
        self.assertEqual(reason_code("Ajustement d'inventaire"), "ajustement_d_inventaire")
        self.assertEqual(reason_code("Consommation (élevage)"), "consommation_elevage")
        codes = {reason_code(label) for label in (*IN_REASONS, *OUT_REASONS)}
        self.assertEqual(len(codes), len({*IN_REASONS, *OUT_REASONS}))

    def test_a_movement_filled_on_a_phone_gives_its_reason_by_its_code(self):
        fields = {"cooperative": "ESP", "article": "riz_paddy", "date_mouvement": "2027-04-12", "type_mouvement": "sortie",
                  "motif": "livraison_aux_cantines_scolaires_pam", "quantite": "100", "piece": "BL-31"}
        stock = get_form("stock")

        result = stock.apply(build_payload(stock, "agent.b", fields, stock.id_base + 9001))

        self.assertEqual(result, CREATED)
        self.assertEqual(StockMovement.objects.get(document="BL-31").reason, "Livraison aux cantines scolaires (PAM)")

    def test_a_reason_of_the_other_kind_is_still_refused_when_given_by_its_code(self):
        fields = {"cooperative": "ESP", "article": "riz_paddy", "date_mouvement": "2027-04-12", "type_mouvement": "entree",
                  "motif": "vente", "quantite": "100"}
        stock = get_form("stock")

        with self.assertRaisesMessage(Exception, "motif « Vente » inconnu pour une entrée"):
            stock.apply(build_payload(stock, "agent.b", fields, stock.id_base + 9002))

    def test_future_date_is_refused(self):
        self.client.force_login(user("coop.esp"))
        response = self.client.post("/stocks/ESP/entree/ajouter/", {
            "item": self.item("riz_paddy").pk, "day": "2027-04-20", "reason": "Achat", "quantity": "10"})
        self.assertIn("La date ne peut pas être après le 19 avril 2027.", plain(response.content.decode()))

    def test_who_may_record_a_movement(self):
        for username, code in (("membre.esp", 403), ("lecteur", 403), ("agence.fao", 403), ("agent.a", 403),
                               ("agent.b", 403), ("admin.fao", 403), ("suivi.maroua", 200), ("coop.esp", 200)):
            self.client.force_login(user(username))
            with self.subTest(username=username):
                self.assertEqual(self.client.get("/stocks/ESP/entree/ajouter/").status_code, code)

    def test_stock_card_excel_has_the_columns_and_the_totals(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/stocks/ESP/riz_blanc/fiche/?format=xlsx")
        self.assertEqual(response.status_code, 200)
        sheet = openpyxl.load_workbook(BytesIO(response.content))["Fiche de stock"]
        rows = list(sheet.iter_rows(values_only=True))
        self.assertEqual(list(rows[0]), ["Date", "Libellé", "Entrée", "Sortie", "Solde"])
        self.assertEqual(rows[1][1], "Solde au début de la période")
        card = services.stock_card(self.esp, self.item("riz_blanc"))
        self.assertEqual(rows[-1][1:], ("Totaux de la période", card.total_in, card.total_out, 3000))
        self.assertEqual(card.opening + card.total_in - card.total_out, Decimal(3000))

    def test_stock_card_page_is_printable(self):
        self.client.force_login(user("coop.esp"))
        response = self.client.get("/stocks/ESP/riz_blanc/fiche/")
        self.assertContains(response, "Fiche de stock")
        self.assertContains(response, "Responsable du magasin")
        self.assertContains(response, "Visé par la coordination")
        self.assertContains(response, "data-print")
        response = self.client.get("/stocks/ESP/riz_blanc/fiche/?du=2027-04-01&au=2027-04-19")
        self.assertContains(response, "du 1er avril 2027 au 19 avril 2027")

    def test_other_cooperative_gets_404_on_espoir_stock(self):
        self.client.force_login(user("coop.lum"))
        self.assertEqual(self.client.get("/stocks/ESP/riz_blanc/fiche/").status_code, 404)
        self.assertEqual(self.client.get("/stocks/ESP/entree/ajouter/").status_code, 404)

    def test_pages_render_for_each_audience(self):
        self.client.force_login(user("lecteur"))
        response = self.client.get("/stocks/?etat=bas")
        self.assertEqual(len(response.context["lines"]), 3)
        self.assertContains(response, "Stock bas")
        self.assertEqual(self.client.get("/stocks/ESP/").status_code, 200)
        self.client.force_login(user("membre.esp"))
        response = self.client.get("/ma-cooperative/stock/")
        self.assertContains(response, "Lecture seule")
        self.assertNotContains(response, "Ajouter une sortie")
        self.assertEqual(self.client.get("/stocks/").status_code, 302)
