"""Les documents de la coopérative. Son administrateur (ou le super administrateur) les dépose ;
les membres, le PAM et l'agent du partenaire les consultent ; les agences et les autres coopératives non."""
import io
import zipfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from core.demo import run_demo_setup
from core.testing import close_response
from plans.models import Cooperative
from registry.models import CooperativeDocument

PDF = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"


def user(username):
    return get_user_model().objects.get(username=username)


def docx_bytes():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def document_post(name="pv-bureau.pdf", content=PDF, **changes):
    data = {"title": "Procès-verbal de la réunion du bureau", "category": "pv", "document_date": "2027-04-15",
            "file": SimpleUploadedFile(name, content)}
    data.update(changes)
    return data


class CooperativeDocumentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        self.esp = Cooperative.objects.get(code="ESP")
        self.statutes = self.esp.documents.get(category="statuts")

    def login(self, username):
        self.client.force_login(user(username))

    def test_demo_has_documents_for_every_cooperative(self):
        self.assertEqual(CooperativeDocument.objects.count(), 36)
        self.assertEqual(self.esp.documents.count(), 6)
        for document in CooperativeDocument.objects.all():
            self.assertTrue(document.file.storage.exists(document.file.name), document.file.name)
            self.assertTrue(document.file.name.startswith(f"documents/{document.cooperative.code}/"))

    def test_member_reads_the_documents_without_changing_them(self):
        self.login("membre.esp")
        response = self.client.get("/ma-cooperative/documents/")
        self.assertContains(response, "Statuts de la coopérative Espoir")
        self.assertContains(response, "Règlement intérieur")
        self.assertContains(response, f'href="{self.statutes.file.url}"')
        self.assertNotContains(response, 'href="/ma-cooperative/documents/ajouter/"')
        self.assertNotContains(response, "/retirer/")
        self.assertEqual(self.client.get("/ma-cooperative/documents/ajouter/").status_code, 403)
        self.assertEqual(self.client.post("/ma-cooperative/documents/ajouter/", document_post()).status_code, 403)
        self.assertEqual(self.client.post(f"/documents/{self.statutes.pk}/retirer/").status_code, 403)
        self.assertTrue(CooperativeDocument.objects.filter(pk=self.statutes.pk).exists())

    def test_coop_admin_adds_a_pdf(self):
        self.login("coop.esp")
        self.assertContains(self.client.get("/ma-cooperative/documents/"), 'href="/ma-cooperative/documents/ajouter/"')
        response = self.client.post("/ma-cooperative/documents/ajouter/", document_post())
        self.assertRedirects(response, "/ma-cooperative/documents/", fetch_redirect_response=False)
        document = self.esp.documents.get(title="Procès-verbal de la réunion du bureau")
        self.assertTrue(document.file.name.startswith("documents/ESP/2027-04-15-"))
        self.assertTrue(document.file.name.endswith(".pdf"))
        self.assertEqual((document.size, document.uploaded_by.username), (len(PDF), "coop.esp"))
        self.assertContains(self.client.get("/ma-cooperative/documents/"), "Procès-verbal de la réunion du bureau")

    def test_coop_admin_adds_a_word_document(self):
        self.login("coop.esp")
        response = self.client.post("/ma-cooperative/documents/ajouter/",
                                    document_post("rapport.docx", docx_bytes(), category="rapport"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.esp.documents.filter(file__endswith=".docx").exists())

    def test_rejects_other_formats(self):
        self.login("coop.esp")
        response = self.client.post("/ma-cooperative/documents/ajouter/", document_post("liste.exe", b"MZ\x90\x00"))
        self.assertContains(response, "Formats acceptés")

    def test_rejects_content_that_does_not_match_the_name(self):
        self.login("coop.esp")
        response = self.client.post("/ma-cooperative/documents/ajouter/", document_post("statuts.pdf", b"MZ\x90\x00abc"))
        self.assertContains(response, "ne correspond pas")
        response = self.client.post("/ma-cooperative/documents/ajouter/", document_post("rapport.docx", PDF))
        self.assertContains(response, "ne correspond pas")

    def test_rejects_files_over_10_mb(self):
        self.login("coop.esp")
        response = self.client.post("/ma-cooperative/documents/ajouter/",
                                    document_post(content=PDF + b"0" * (10 * 1024 * 1024)))
        self.assertContains(response, "10 Mo")

    def test_rejects_a_future_date(self):
        self.login("coop.esp")
        response = self.client.post("/ma-cooperative/documents/ajouter/", document_post(document_date="2027-05-02"))
        self.assertContains(response, "futur")

    def test_file_access_follows_the_rights(self):
        url = self.statutes.file.url
        for username in ("membre.esp", "coop.esp", "agent.b", "suivi.maroua", "admin"):
            self.login(username)
            response = self.client.get(url)
            close_response(response)  # libère le fichier (Windows le verrouille tant qu'il est ouvert)
            self.assertEqual(response.status_code, 200, username)
            self.assertEqual(response["Content-Type"], "application/pdf")
        for username in ("agent.a", "agence.fao", "lecteur", "coop.lum"):
            self.login(username)
            self.assertEqual(self.client.get(url).status_code, 404, username)

    def test_staff_page_shows_the_sheet_and_the_documents(self):
        self.login("admin")
        response = self.client.get("/cooperatives/ESP/")
        self.assertContains(response, "Fiche de la coopérative")
        self.assertContains(response, "Statuts de la coopérative Espoir")
        self.assertContains(response, 'href="/cooperatives/ESP/documents/ajouter/"')
        self.login("suivi.maroua")
        response = self.client.get("/cooperatives/ESP/")
        self.assertContains(response, "Statuts de la coopérative Espoir")
        self.assertNotContains(response, 'href="/cooperatives/ESP/documents/ajouter/"')
        self.login("agent.b")
        self.assertEqual(self.client.get("/cooperatives/ESP/").status_code, 200)
        self.login("agent.a")
        self.assertEqual(self.client.get("/cooperatives/ESP/").status_code, 404)
        for username in ("agence.fao", "lecteur", "coop.esp"):
            self.login(username)
            self.assertEqual(self.client.get("/cooperatives/ESP/").status_code, 403, username)

    def test_plan_page_links_to_the_sheet_for_teams_only(self):
        self.login("admin")
        self.assertContains(self.client.get("/plans/ESP/"), 'href="/cooperatives/ESP/"')
        self.login("agence.fao")
        response = self.client.get("/plans/ESP/")
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'href="/cooperatives/ESP/"')

    def test_super_admin_adds_and_removes_from_the_staff_page(self):
        self.login("admin")
        response = self.client.post("/cooperatives/LUM/documents/ajouter/", document_post(category="contrat"))
        self.assertRedirects(response, "/cooperatives/LUM/", fetch_redirect_response=False)
        document = CooperativeDocument.objects.get(cooperative__code="LUM", category="contrat")
        response = self.client.post(f"/documents/{document.pk}/retirer/")
        self.assertRedirects(response, "/cooperatives/LUM/", fetch_redirect_response=False)
        self.assertFalse(CooperativeDocument.objects.filter(pk=document.pk).exists())
        self.login("suivi.maroua")
        self.assertEqual(self.client.get("/cooperatives/LUM/documents/ajouter/").status_code, 403)

    def test_coop_admin_removes_its_own_document_only(self):
        self.login("coop.esp")
        self.client.post("/ma-cooperative/documents/ajouter/", document_post())
        document = self.esp.documents.get(title="Procès-verbal de la réunion du bureau")
        storage, name = document.file.storage, document.file.name
        self.login("coop.lum")
        self.assertEqual(self.client.post(f"/documents/{document.pk}/retirer/").status_code, 404)
        self.login("coop.esp")
        response = self.client.post(f"/documents/{document.pk}/retirer/")
        self.assertRedirects(response, "/ma-cooperative/documents/", fetch_redirect_response=False)
        self.assertFalse(CooperativeDocument.objects.filter(pk=document.pk).exists())
        self.assertFalse(storage.exists(name))

    def test_coop_home_shows_the_latest_documents(self):
        self.login("membre.esp")
        response = self.client.get("/ma-cooperative/")
        self.assertContains(response, "Documents de la coopérative")
        self.assertContains(response, 'href="/ma-cooperative/documents/"')
