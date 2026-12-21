"""Le français partout : accents, majuscules accentuées, « œ », apostrophe typographique, espaces insécables, accents
décomposés (saisis sur certains appareils), fichiers enregistrés par Excel sous Windows, noms de fichiers accentués."""
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from core import access, audit
from core import permissions as perms
from core.exports import add_sheet, new_workbook, workbook_response
from core.filters import CoopFilters
from core.models import AuditEntry
from core.text import fold, french_sort_key
from kobo.tests.test_kobo import make_user
from plans.importer import apply_plan_workbook
from plans.models import Commitment, Cooperative, Market
from plans.tests import factories
from plans.tests.test_import import as_file, column, filled_template
from prices.importer import read_file
from prices.models import PriceProduct
from prices.views import TEMPLATE_HEADER
from registry.pdf import one_page

PLAN_TEXT = "Réhabiliter l’aire de séchage «\u00a0Œuvre commune\u00a0» (1\u00a0500\u202fm², coût\u00a0: 2\u00a0%)"


class FoldTests(SimpleTestCase):
    def test_accents_case_ligatures_apostrophes_and_spaces_fold_away(self):
        self.assertEqual(fold("Éveil d’Œuvre\u00a0: Tchéré"), "eveil d'oeuvre : tchere")

    def test_a_decomposed_accent_folds_like_a_composed_one(self):
        self.assertEqual(fold("E\u0301cole de Kae\u0301le\u0301"), fold("École de Kaélé"))

    def test_french_order_keeps_accented_capitals_with_their_letter(self):
        names = ["Zina", "Éleveurs de Mokolo", "avenir", "Espoir", "Écho du Logone"]

        self.assertEqual(sorted(names, key=french_sort_key),
                         ["avenir", "Écho du Logone", "Éleveurs de Mokolo", "Espoir", "Zina"])


class SearchAndOrderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.zina = factories.cooperative("ZIN", "Zina")
        cls.eleveurs = factories.cooperative("ELE", "Éleveurs de Tchéré", commune="Kaélé")
        cls.avenir = factories.cooperative("AVE", "Avenir")
        cls.espoir = factories.cooperative("ESP", "Coopérative d’Espoir")
        factories.commitment("ELE-01", factories.date(2027, 6, 30), coop=cls.eleveurs, text=PLAN_TEXT)
        cls.treasurer = make_user("6 77 00 11 22", perms.COOPERATIVE, cooperative=cls.eleveurs)
        cls.treasurer.profile.display_name = "Trésorerie"
        cls.treasurer.profile.save()
        cls.admin = make_user("admin.essai", perms.ADMIN)

    def search(self, text: str):
        return list(CoopFilters(keys=("q",), base=Cooperative.objects.all(), values={"q": text}).cooperatives)

    def test_cooperatives_come_in_french_order(self):
        self.assertEqual(list(Cooperative.objects.values_list("name", flat=True)),
                         ["Avenir", "Coopérative d’Espoir", "Éleveurs de Tchéré", "Zina"])

    def test_the_cooperative_filter_lists_names_in_french_order(self):
        options = CoopFilters(keys=("cooperative",), base=Cooperative.objects.all()).options()["cooperative"]

        self.assertEqual([label for _code, label in options], ["Avenir", "Coopérative d’Espoir", "Éleveurs de Tchéré", "Zina"])

    def test_the_dashboard_search_ignores_accents_and_capitals(self):
        for text in ("tchere", "TCHÉRÉ", "Tchéré", "kaele", "rehabiliter", "OEUVRE COMMUNE"):
            with self.subTest(text=text):
                self.assertEqual(self.search(text), [self.eleveurs])

    def test_a_typographic_apostrophe_matches_a_straight_one(self):
        self.assertEqual(self.search("d'espoir"), [self.espoir])
        self.assertEqual(self.search("d’espoir"), [self.espoir])

    def test_the_account_search_ignores_accents_and_capitals(self):
        users = get_user_model().objects.all()
        for text in ("tresorerie", "TRÉSORERIE", "Trésorerie", "eleveurs de tchere", "ÉLEVEURS"):
            with self.subTest(text=text):
                self.assertIn(self.treasurer, access.matching(users, text))

    def test_the_access_journal_search_ignores_accents_and_capitals(self):
        entry = audit.record(AuditEntry.PASSWORD_CHANGED, actor=self.treasurer, target=self.treasurer)
        for text in ("tchere", "ÉLEVEURS DE TCHÉRÉ"):
            with self.subTest(text=text):
                self.assertEqual(audit.entries_for(self.admin, text), [entry])


class FilesTests(TestCase):
    def test_a_plan_written_in_french_comes_back_letter_for_letter(self):
        workbook = filled_template(nom="Coopérative d’Éleveurs de Kae\u0301le\u0301")
        commitments = workbook["Engagements"]
        commitments.cell(2, column(commitments, "engagement")).value = PLAN_TEXT

        result = apply_plan_workbook(as_file(workbook))

        self.assertTrue(result.ok, result.errors)
        self.assertEqual(Commitment.objects.get().text, PLAN_TEXT)
        self.assertEqual(Cooperative.objects.get().name, "Coopérative d’Éleveurs de Kaélé")  # accents recomposés

    def test_a_price_file_saved_by_excel_under_windows_is_read_with_its_accents(self):
        Market.objects.create(code="TCH", name="Tchéré")
        PriceProduct.objects.create(code="mais", label="Maïs", unit="FCFA/kg")
        text = f"{TEMPLATE_HEADER}\r\n2026-11-30;TCH;Tchéré;mais;Maïs;FCFA/kg;250;Relevé de l’agent\r\n"

        parsed = read_file(SimpleUploadedFile("prix.csv", text.encode("cp1252")))

        self.assertEqual((parsed.errors, parsed.prices), ([], 1))
        self.assertEqual(parsed.surveys[0].source, "Relevé de l’agent")

    def test_the_price_template_opens_in_excel_with_its_accents(self):
        self.client.force_login(make_user("suivi.essai", perms.SUIVI))

        response = self.client.get("/prix/importer/modele.csv")

        self.assertTrue(response.content.startswith("\ufeff".encode("utf-8")), response.content[:20])

    def test_a_file_name_with_accents_reaches_the_browser_intact(self):
        workbook = new_workbook()
        add_sheet(workbook, "Fiche", ["Article"], [["Maïs"]])

        response = workbook_response(workbook, "fiche_de_stock_Éveil.xlsx")

        self.assertIn("filename*=utf-8''fiche_de_stock_%C3%89veil.xlsx", response["Content-Disposition"])


class PdfTests(SimpleTestCase):
    def test_french_typography_survives_in_a_pdf(self):
        pdf = one_page("Fiche de l’Œuvre", ["Prix\u202f: 1\u202f500 FCFA, «\u00a0maïs\u00a0»"], "Pied de page")

        self.assertIn("Fiche de l’Œuvre".encode("cp1252"), pdf)
        self.assertIn("Prix\u00a0: 1\u00a0500 FCFA, «\u00a0maïs\u00a0»".encode("cp1252"), pdf)
        self.assertNotIn(b"?", pdf)

    def test_letters_of_cameroonian_languages_do_not_become_question_marks(self):
        pdf = one_page("Coopérative de Ɓaɗi", ["Ƴaaŋde"], "Pied de page")

        self.assertNotIn(b"?", pdf)
        self.assertIn("Coopérative de Badi".encode("cp1252"), pdf)
