"""Import Excel des plans : fichier de démonstration, idempotence, erreurs ligne par ligne, pages."""
from datetime import date, datetime
from io import BytesIO

import openpyxl
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from core.models import UserProfile
from plans.importer import apply_plan_workbook, check_plan_workbook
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
