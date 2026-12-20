"""Import Excel des plans : fichier de démonstration, idempotence, erreurs ligne par ligne, pages."""
from datetime import date, datetime
from io import BytesIO

import openpyxl
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from core.models import UserProfile
from plans.constants import DOMAINS, REGIONS, SECTORS
from plans.importer import apply_plan_workbook, check_plan_workbook, template_workbook
from plans.reference import MARKETS
from plans.models import Commitment, Cooperative, Plan

DEMO_FILE = settings.DEMO_DATA_DIR / "plans_engagement_demo.xlsx"


def demo_workbook():
    return openpyxl.load_workbook(DEMO_FILE)


def as_file(workbook) -> BytesIO:
    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    return buffer


def find_row(sheet, code: str) -> int:
    for row in range(2, sheet.max_row + 1):
        if sheet.cell(row, 1).value == code:
            return row
    raise AssertionError(code)


def column(sheet, name: str) -> int:
    return [cell.value for cell in sheet[1]].index(name) + 1


class ImporterTests(TestCase):
    def test_demo_file_gives_16_cooperatives_and_128_commitments(self):
        with open(DEMO_FILE, "rb") as handle:
            result = apply_plan_workbook(handle)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(Cooperative.objects.count(), 16)
        self.assertEqual(Plan.objects.count(), 16)
        self.assertEqual(Commitment.objects.count(), 128)
        self.assertEqual(result.created, {"cooperatives": 16, "commitments": 128})
        esp07 = Commitment.objects.get(code="ESP-07")
        self.assertEqual(esp07.due_date, date(2027, 6, 30))
        self.assertEqual(esp07.unit, "t")
        espoir = Cooperative.objects.get(code="ESP")
        self.assertEqual((espoir.name, espoir.commune, espoir.sector, espoir.partner.code), ("Espoir", "Yagoua", "riz", "B"))

    def test_second_import_changes_nothing(self):
        with open(DEMO_FILE, "rb") as handle:
            apply_plan_workbook(handle)
        with open(DEMO_FILE, "rb") as handle:
            result = apply_plan_workbook(handle)
        self.assertTrue(result.ok)
        self.assertEqual(result.created, {"cooperatives": 0, "commitments": 0})
        self.assertEqual(result.updated, {"cooperatives": 0, "commitments": 0})

    def test_unknown_domain_is_reported_and_nothing_is_written(self):
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        row = find_row(sheet, "ESP-04")
        sheet.cell(row, column(sheet, "domaine")).value = "pratique"
        result = apply_plan_workbook(as_file(workbook))
        self.assertFalse(result.ok)
        self.assertIn(f"Ligne {row} : domaine inconnu « pratique »", result.errors)
        self.assertEqual(Cooperative.objects.count(), 0)
        self.assertEqual(Commitment.objects.count(), 0)

    def test_missing_column_gives_a_clear_error(self):
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        sheet.delete_cols(column(sheet, "echeance"))
        result = check_plan_workbook(as_file(workbook))
        self.assertFalse(result.ok)
        self.assertIn("Feuille Engagements : colonne « echeance » absente.", result.errors)

    def test_text_date_is_accepted(self):
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        row = find_row(sheet, "ESP-04")
        sheet.cell(row, column(sheet, "echeance")).value = "31/03/2027"
        result = apply_plan_workbook(as_file(workbook))
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(Commitment.objects.get(code="ESP-04").due_date, date(2027, 3, 31))

    def test_duplicate_code_is_an_error(self):
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        first = find_row(sheet, "ESP-07")
        second = find_row(sheet, "ESP-08")
        sheet.cell(second, 1).value = "ESP-07"
        result = check_plan_workbook(as_file(workbook))
        self.assertFalse(result.ok)
        self.assertIn(f"Ligne {second} : code d'engagement en double « ESP-07 » (déjà ligne {first})", result.errors)

    def test_unknown_cooperative_and_bad_date(self):
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        row = find_row(sheet, "ESP-08")
        sheet.cell(row, column(sheet, "code_cooperative")).value = "XYZ"
        sheet.cell(row, column(sheet, "echeance")).value = "bientôt"
        result = check_plan_workbook(as_file(workbook))
        self.assertIn(f"Ligne {row} : coopérative inconnue « XYZ »", result.errors)
        self.assertIn(f"Ligne {row} : échéance illisible « bientôt » (écrire 31/03/2027)", result.errors)

    def test_not_an_excel_file(self):
        result = check_plan_workbook(BytesIO(b"ceci n'est pas un classeur"))
        self.assertFalse(result.ok)
        self.assertEqual(result.errors, ["Fichier illisible : enregistrez-le au format Excel (.xlsx)."])

    def test_modified_commitment_is_counted_as_updated(self):
        with open(DEMO_FILE, "rb") as handle:
            apply_plan_workbook(handle)
        workbook = demo_workbook()
        sheet = workbook["Engagements"]
        row = find_row(sheet, "ESP-07")
        sheet.cell(row, column(sheet, "echeance")).value = datetime(2027, 7, 31)
        result = apply_plan_workbook(as_file(workbook))
        self.assertEqual(result.updated, {"cooperatives": 0, "commitments": 1})
        self.assertEqual(Commitment.objects.get(code="ESP-07").due_date, date(2027, 7, 31))


class ImportPageTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.suivi = users.create_user("suivi.test", password="x")
        UserProfile.objects.create(user=self.suivi, role="suivi")
        self.reader = users.create_user("lecteur.test", password="x")
        UserProfile.objects.create(user=self.reader, role="lecteur")

    def upload(self):
        with open(DEMO_FILE, "rb") as handle:
            content = handle.read()
        return SimpleUploadedFile("plans.xlsx", content, content_type="application/vnd.ms-excel")

    def test_reader_gets_403(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get("/import/").status_code, 403)

    def test_check_preview_then_confirm(self):
        self.client.force_login(self.suivi)
        page = self.client.get("/import/")
        self.assertContains(page, "Télécharger le modèle")
        preview = self.client.post("/import/", {"fichier": self.upload()})
        self.assertContains(preview, "Confirmer l'import")
        self.assertContains(preview, "128")
        self.assertEqual(Commitment.objects.count(), 0)
        token = preview.context["token"]
        done = self.client.post("/import/confirmer/", {"token": token}, follow=True)
        self.assertContains(done, "Import terminé")
        self.assertEqual(Commitment.objects.count(), 128)

    def test_template_download(self):
        self.client.force_login(self.suivi)
        response = self.client.get("/import/modele.xlsx")
        self.assertEqual(response.status_code, 200)
        workbook = openpyxl.load_workbook(BytesIO(response.content))
        self.assertEqual(workbook["Engagements"].cell(1, 8).value, "echeance")
        self.assertEqual(workbook["Cooperatives"].max_row, 2)


def filled_template(**changes):
    """Le modèle une fois rempli : la ligne d'exemple de chaque feuille remplacée par une vraie ligne."""
    workbook = template_workbook()
    coops, commitments = workbook["Cooperatives"], workbook["Engagements"]
    values = {"nom": "Coopérative de Yagoua", **changes}
    for name, value in values.items():
        coops.cell(2, column(coops, name)).value = value
    commitments.cell(2, column(commitments, "engagement")).value = "Livrer 8 t de riz paddy au magasin"
    return workbook


class RealDataGuardsTests(TestCase):
    """Garde-fous pour de vraies données : la ligne d'exemple du modèle n'entre pas dans la base, et une région
    s'écrit toujours comme le programme l'écrit."""

    def test_the_example_rows_left_in_the_template_are_refused(self):
        result = apply_plan_workbook(as_file(template_workbook()))

        self.assertFalse(result.ok)
        self.assertEqual(len(result.errors), 2, result.errors)
        self.assertTrue(result.errors[0].startswith("Coopératives, ligne 2"), result.errors)
        self.assertTrue(result.errors[1].startswith("Ligne 2"), result.errors)
        for error in result.errors:
            self.assertIn("ligne d'exemple du modèle", error)
        self.assertEqual(Cooperative.objects.count(), 0)

    def test_the_template_is_accepted_once_its_example_rows_are_replaced(self):
        result = apply_plan_workbook(as_file(filled_template()))

        self.assertTrue(result.ok, result.errors)
        self.assertEqual(Cooperative.objects.get().name, "Coopérative de Yagoua")
        self.assertEqual(Commitment.objects.get().text, "Livrer 8 t de riz paddy au magasin")

    def test_a_region_is_stored_as_the_programme_writes_it(self):
        for typed, stored in (("extreme nord", "Extrême-Nord"), ("EXTRÊME-NORD", "Extrême-Nord"),
                              (" adamaoua ", "Adamaoua"), ("EST", "Est")):
            with self.subTest(typed=typed):
                result = apply_plan_workbook(as_file(filled_template(region=typed)))

                self.assertTrue(result.ok, result.errors)
                self.assertEqual(Cooperative.objects.get().region, stored)

    def test_a_region_outside_the_programme_is_reported_and_nothing_is_written(self):
        result = apply_plan_workbook(as_file(filled_template(region="Nord")))

        self.assertFalse(result.ok)
        self.assertEqual(len(result.errors), 1, result.errors)
        self.assertIn("région inconnue", result.errors[0])
        self.assertIn("Extrême-Nord, Adamaoua ou Est", result.errors[0])
        self.assertEqual(Cooperative.objects.count(), 0)


class TemplateTests(TestCase):
    """Le modèle à remplir dit ce qu'un vrai fichier demande, et propose une liste là où le choix est fermé."""

    def setUp(self):
        self.workbook = openpyxl.load_workbook(as_file(template_workbook()))
        self.notes = "\n".join(str(row[0].value or "") for row in self.workbook["Lisez-moi"].iter_rows())

    def lists(self, sheet) -> dict:
        return {str(rule.sqref): rule.formula1.strip('"').split(",") for rule in sheet.data_validations.dataValidation}

    def test_the_notes_say_to_replace_the_example_rows(self):
        self.assertIn("est un exemple", self.notes)
        self.assertIn("remplacez-la", self.notes)

    def test_the_notes_name_the_regions_and_the_market_codes(self):
        for expected in (*REGIONS, *MARKETS):
            with self.subTest(expected=expected):
                self.assertIn(expected, self.notes)

    def test_the_notes_no_longer_name_the_partners_of_the_demonstration(self):
        self.assertNotIn("Partenaire B", self.notes)
        self.assertIn("code court", self.notes)

    def test_closed_columns_offer_a_list(self):
        self.assertEqual(self.lists(self.workbook["Cooperatives"]), {"C2:C501": list(REGIONS), "F2:F501": list(SECTORS)})
        self.assertEqual(self.lists(self.workbook["Engagements"]), {"C2:C501": list(DOMAINS)})
