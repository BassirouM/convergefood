"""Prix des marchés, relevés reçus du formulaire Kobo « Relevé de prix »."""
from datetime import date
from io import BytesIO
from pathlib import Path

import openpyxl
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from kobo.models import KoboExchange, MockSubmission, SentEntry
from kobo.registry import get_form
from kobo.simulation import kobo_username
from kobo.sync import run_sync
from kobo.tests.scripted import ScriptedServer, json_answer
from prices import services
from prices.models import PriceRecord

APRIL_19 = date(2027, 4, 19)
HEADER = "semaine;code_marche;marche;code_produit;produit;unite;prix_fcfa;source\n"


def user(username):
    return get_user_model().objects.get(username=username)


def plain(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\u202f", " ")


def csv_file(*lines: str) -> SimpleUploadedFile:
    return SimpleUploadedFile("prix.csv", (HEADER + "".join(line + "\n" for line in lines)).encode("utf-8"),
                              content_type="text/csv")


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class PriceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def kobo_count(self) -> int:
        return MockSubmission.objects.filter(asset_uid=get_form("prix").mock_uid).count()

    def price(self, market: str, product: str, week: date = APRIL_19) -> int:
        return PriceRecord.objects.get(week=week, market__code=market, product__code=product).price

    def test_576_prices_come_from_72_kobo_surveys(self):
        self.assertEqual(PriceRecord.objects.count(), 576)
        self.assertEqual(self.kobo_count(), 72)
        run = run_sync(form="prix")
        self.assertEqual((run.received, run.created, run.unchanged, run.error_count), (72, 0, 72, 0))

    def test_default_week_is_the_last_one_before_today(self):
        self.assertEqual(services.latest_week(), APRIL_19)
        table = services.price_table()
        self.assertEqual(table.week, APRIL_19)
        self.assertEqual((len(table.markets), len(table.products)), (6, 8))

    def test_variation_rule(self):
        self.assertEqual(services.variation_pct(250, 295), 18)
        self.assertEqual(services.variation_pct(275, 230), -16)
        self.assertEqual(services.variation_pct(400, 402), 1)  # 0,5 % : arrondi vers le haut
        self.assertEqual(services.variation(1000, 1005).direction, "stable")  # moins de 1 %
        self.assertTrue(services.variation(200, 231).flagged)  # 15,5 % : alerte
        self.assertFalse(services.variation(200, 230).flagged)  # 15 % pile : pas d'alerte

    def test_exactly_two_alerts_with_the_spec_text(self):
        titles = sorted(plain(alert.title) for alert in services.price_alerts())
        self.assertEqual(titles, [
            "Maïs grain à Kousseri : baisse de 16 % en une semaine (275 → 230 FCFA/kg).",
            "Oignon à Maroua : hausse de 18 % en une semaine (250 → 295 FCFA/kg).",
        ])

    def test_alerts_follow_the_account(self):
        self.assertEqual(services.price_alerts(user("coop.esp")), [])  # filière riz
        self.assertEqual(len(services.price_alerts(user("coop.vic"))), 1)  # filière oignon
        self.assertEqual(len(services.price_alerts(user("agent.b"))), 2)
        self.assertEqual(len(services.price_alerts(user("agence.fao"))), 2)

    def test_entry_is_prefilled_with_the_previous_week(self):
        PriceRecord.objects.filter(week=APRIL_19, market__code="MAR").delete()
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/prix/saisir/?semaine=2027-04-19&marche=MAR")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"]["prix_oignon"].value(), 250)

    def test_entry_goes_to_kobo_then_to_the_platform(self):
        self.client.force_login(user("suivi.maroua"))
        form = self.client.get("/prix/saisir/?semaine=2027-04-19&marche=MAR").context["form"]
        data = {field.name: field.value() for field in form}
        data.update(prix_oignon="300", source="Relevé du lundi matin")
        response = self.client.post("/prix/saisir/", data)
        self.assertRedirects(response, "/prix/?semaine=2027-04-19", fetch_redirect_response=False)
        self.assertEqual(self.kobo_count(), 73)
        record = PriceRecord.objects.get(week=APRIL_19, market__code="MAR", product__code="oignon")
        self.assertEqual((record.price, record.submitted_by, record.source),
                         (300, kobo_username(user("suivi.maroua")), "Relevé du lundi matin"))
        self.assertEqual(PriceRecord.objects.count(), 576)
        page = self.client.get("/prix/?semaine=2027-04-19")
        self.assertIn("Relevé enregistré dans Kobo : Maroua, semaine du 19 avril 2027 (8 prix).",
                      plain(page.content.decode()))

    def test_entry_refuses_a_wrong_price_and_an_empty_survey(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/prix/saisir/", {"semaine": "2027-04-19", "marche": "MAR", "prix_oignon": "-5"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        response = self.client.post("/prix/saisir/", {"semaine": "2027-04-19", "marche": "MAR"})
        self.assertIn("Saisissez au moins un prix.", plain(response.content.decode()))
        self.assertEqual(self.kobo_count(), 72)

    def test_who_may_enter_and_import_prices(self):
        for username, entry, upload in (("admin", 200, 200), ("suivi.maroua", 200, 200), ("agent.a", 403, 403),
                                        ("admin.fao", 403, 403),
                                        ("lecteur", 403, 403), ("agence.fao", 403, 403), ("coop.esp", 403, 403),
                                        ("membre.esp", 403, 403)):
            self.client.force_login(user(username))
            with self.subTest(username=username):
                self.assertEqual(self.client.get("/prix/saisir/").status_code, entry)
                self.assertEqual(self.client.get("/prix/importer/").status_code, upload)

    def test_import_of_the_demo_file_changes_nothing(self):
        self.client.force_login(user("suivi.maroua"))
        content = (Path(settings.DEMO_DATA_DIR) / "prix_marches_demo.csv").read_bytes()
        upload = SimpleUploadedFile("prix_marches_demo.csv", content, content_type="text/csv")
        response = self.client.post("/prix/importer/", {"fichier": upload}, follow=True)
        self.assertIn("72 relevés lus (576 prix)", plain(response.content.decode()))
        self.assertEqual((PriceRecord.objects.count(), self.kobo_count()), (576, 72))

    def test_import_sends_only_changed_surveys_to_kobo(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/prix/importer/", {"fichier": csv_file(
            "2027-04-19;MAR;Maroua;oignon;Oignon;FCFA/kg;310;Relevé corrigé",
            "2027-04-19;YAG;Yagoua;oignon;Oignon;FCFA/kg;230;Relevé hebdomadaire (fictif)",
        )}, follow=True)
        self.assertIn("1 envoyé à Kobo", plain(response.content.decode()))
        self.assertEqual((self.price("MAR", "oignon"), self.price("YAG", "oignon")), (310, 230))
        self.assertEqual(self.kobo_count(), 73)

    def test_an_import_stopped_by_the_real_kobo_says_what_was_already_sent(self):
        """Un relevé parti dans le vrai Kobo ne se reprend pas : le message dit ce qui est parti et quoi faire."""
        described = json_answer({"title": "Relevé de prix", "id_string": "releve_prix", "uuid": "u"})
        script = [described, (201, {}, b""), described, (503, {}, b"")]
        live = {"KOBO_MODE": "live", "KOBO_API": "ona", "KOBO_TOKEN": "jeton", "KOBO_ASSET_UID_PRIX": "4373",
                "KOBO_SUBMISSION_URL": "", "KOBO_RETRY_BACKOFF": 0}
        self.client.force_login(user("suivi.maroua"))
        with ScriptedServer(script) as server, self.settings(KOBO_URL=server.url, **live):
            response = self.client.post("/prix/importer/", {"fichier": csv_file(
                "2027-04-19;MAR;Maroua;oignon;Oignon;FCFA/kg;310;Relevé corrigé",
                "2027-04-19;YAG;Yagoua;oignon;Oignon;FCFA/kg;235;Relevé corrigé",
            )})

        text = plain(response.content.decode())
        self.assertIn("Import arrêté", text)
        self.assertIn("1 relevé déjà envoyé à Kobo", text)
        self.assertIn("Le serveur a répondu 503", text)
        self.assertNotIn("rien n", text)
        self.assertEqual(SentEntry.objects.count(), 2)  # qui a fait chaque envoi, même celui que Kobo n'a pas reçu
        failed = KoboExchange.objects.filter(direction=KoboExchange.WRITE, form="prix", ok=False)
        self.assertEqual(failed.count(), 1)

    def test_import_lists_errors_and_imports_nothing(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/prix/importer/", {"fichier": csv_file(
            "2027-04-19;XXX;Marché inconnu;oignon;Oignon;FCFA/kg;310;",
            "2027-04-19;MAR;Maroua;oignon;Oignon;FCFA/kg;abc;",
            "2027-04-26;MAR;Maroua;oignon;Oignon;FCFA/kg;300;",
        )})
        text = plain(response.content.decode())
        self.assertIn("Ligne 2", text)
        self.assertIn("Ligne 3", text)
        self.assertIn("Ligne 4", text)
        self.assertEqual((self.price("MAR", "oignon"), self.kobo_count()), (295, 72))

    def test_pages_and_excel_export(self):
        self.client.force_login(user("lecteur"))
        response = self.client.get("/prix/")
        self.assertNotContains(response, "Prix fictifs de démonstration.")
        self.assertEqual(len(response.context["table"].flagged), 2)
        response = self.client.get("/prix/?marche=MAR&produit=oignon")
        self.assertEqual((len(response.context["table"].rows), len(response.context["table"].markets)), (1, 1))
        response = self.client.get("/prix/oignon/")
        self.assertContains(response, "<svg")
        self.assertContains(response, "Kaélé")
        workbook = openpyxl.load_workbook(BytesIO(self.client.get("/prix/?format=xlsx").content))
        self.assertEqual(workbook.active.max_row, 577)

    def test_cooperative_tab_shows_its_sector_with_its_market_first(self):
        self.client.force_login(user("coop.esp"))
        self.assertRedirects(self.client.get("/prix/"), "/ma-cooperative/prix/", fetch_redirect_response=False)
        response = self.client.get("/ma-cooperative/prix/")
        rows = response.context["table"].rows
        self.assertEqual([row.product.code for row in rows], ["riz_paddy", "riz_blanc"])
        self.assertEqual(rows[0].cells[0].market.code, "YAG")
        self.assertContains(response, "votre marché de référence")
