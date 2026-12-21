"""La rubrique « Ressources du projet ».

La coordination, les agences des Nations unies et le MINADER la consultent ; la coordination ajoute, une agence
propose et la coordination valide ; ni les coopératives, ni leurs membres, ni les agents de terrain n'y entrent.
"""
import io
import zipfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from core import permissions as perms
from core.demo import run_demo_setup
from core.testing import close_response
from kobo.tests.test_kobo import make_user
from resources import files, rules
from resources.models import Resource

PDF = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
READERS = ("admin", "suivi.maroua", "lecteur", "agence.fao", "minader", "admin.fao")
OUTSIDERS = ("coop.esp", "membre.esp", "agent.a")
SAMPLE = "Document de projet ConvergeFood (exemple)"
TITLE = "Évaluation des coopératives, situation de référence"


def user(username):
    return get_user_model().objects.get(username=username)


def pptx_bytes():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("ppt/presentation.xml", "<p:presentation/>")
    return buffer.getvalue()


def resource_post(**changes):
    data = {"title": TITLE, "category": "evaluation", "summary": "Profil de maturité des organisations.",
            "document_date": "2026-09-30", "file": SimpleUploadedFile("évaluation.pdf", PDF), "link": ""}
    data.update(changes)
    return data


class AccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_coordination_the_agencies_and_the_minader_open_the_library(self):
        for username in READERS:
            with self.subTest(username):
                self.client.force_login(user(username))
                response = self.client.get("/ressources/")
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, SAMPLE)
                self.assertContains(response, 'href="/ressources/"')

    def test_cooperatives_their_members_and_field_agents_stay_out(self):
        for username in OUTSIDERS:
            with self.subTest(username):
                self.client.force_login(user(username))
                self.assertEqual(self.client.get("/ressources/").status_code, 403)
                self.assertNotContains(self.client.get("/", follow=True), 'href="/ressources/"')

    def test_a_visitor_without_account_is_sent_to_the_sign_in_page(self):
        response = self.client.get("/ressources/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/connexion/", response["Location"])

    def test_read_only_accounts_neither_add_nor_publish_nor_remove(self):
        item = Resource.objects.get(category="article")
        for username in ("lecteur", "minader", "agence.fao"):
            with self.subTest(username):
                self.client.force_login(user(username))
                self.assertNotContains(self.client.get("/ressources/"), "une ressource</a>")
                self.assertEqual(self.client.get("/ressources/ajouter/").status_code, 403)
                self.assertEqual(self.client.post("/ressources/ajouter/", resource_post()).status_code, 403)
                self.assertEqual(self.client.post(f"/ressources/{item.pk}/publier/").status_code, 403)
                self.assertEqual(self.client.post(f"/ressources/{item.pk}/retirer/").status_code, 403)
        self.assertEqual(Resource.objects.count(), 4)

    def test_a_file_reaches_the_readers_only(self):
        url = Resource.objects.exclude(file="").first().file.url
        for username in READERS + OUTSIDERS:
            with self.subTest(username):
                self.client.force_login(user(username))
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200 if username in READERS else 404)
                close_response(response)

    @override_settings(MODULES=("registre",))
    def test_the_module_switched_off_disappears(self):
        self.client.force_login(user("admin"))
        self.assertEqual(self.client.get("/ressources/").status_code, 404)
        self.assertNotContains(self.client.get("/"), 'href="/ressources/"')


class PublishingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_coordination_publishes_at_once(self):
        self.client.force_login(user("admin"))
        response = self.client.post("/ressources/ajouter/", resource_post(), follow=True)
        self.assertContains(response, "est publiée")
        item = Resource.objects.get(title=TITLE)
        self.assertEqual((item.review_status, item.organization), ("publie", ""))
        self.assertTrue(item.file.name.startswith("ressources/evaluation-des-cooperatives-situation-de-reference-"))
        self.client.force_login(user("minader"))
        page = self.client.get("/ressources/")
        self.assertContains(page, TITLE)
        self.assertContains(page, "PDF, 1\u00a0Ko, septembre 2026")

    def test_an_agency_proposes_and_the_coordination_validates(self):
        self.client.force_login(user("admin.fao"))
        response = self.client.post("/ressources/ajouter/", resource_post(
            title="Article sur les coopératives laitières", category="article", file="",
            link="https://www.fao.org/cameroun/fr/"), follow=True)
        self.assertContains(response, "est proposée")
        item = Resource.objects.get(title="Article sur les coopératives laitières")
        self.assertEqual((item.review_status, item.organization), ("attente", "FAO"))
        own_page = self.client.get("/ressources/").content.decode()
        self.assertEqual(own_page.count("Article sur les coopératives laitières"), 1)  # dans « Vos propositions »
        self.client.force_login(user("minader"))
        self.assertNotContains(self.client.get("/ressources/"), "Article sur les coopératives laitières")

        self.client.force_login(user("admin"))
        self.assertContains(self.client.get("/ressources/"), "À valider")
        self.assertContains(self.client.get("/"), "1 ressource proposée par une agence à valider")
        self.client.post(f"/ressources/{item.pk}/publier/")
        item.refresh_from_db()
        self.assertEqual(item.review_status, "publie")

        self.client.force_login(user("minader"))
        page = self.client.get("/ressources/")
        self.assertContains(page, "Article sur les coopératives laitières")
        self.assertContains(page, 'href="https://www.fao.org/cameroun/fr/" target="_blank" rel="noopener noreferrer"')
        self.assertContains(page, "Lien vers fao.org")
        self.assertContains(page, "ressource de la FAO")

        self.client.force_login(user("admin.fao"))
        self.assertEqual(self.client.post(f"/ressources/{item.pk}/retirer/").status_code, 403)
        self.assertTrue(Resource.objects.filter(pk=item.pk).exists())

    def test_a_proposal_sent_back_carries_the_remark_to_its_agency_only(self):
        self.client.force_login(user("admin.fao"))
        self.client.post("/ressources/ajouter/", resource_post(title="Fiche d'information de la FAO",
                                                              category="fiche"))
        item = Resource.objects.get(title="Fiche d'information de la FAO")
        self.client.force_login(user("admin"))
        self.client.post(f"/ressources/{item.pk}/renvoyer/", {"remarque": "Ajoutez la date de la fiche."})
        item.refresh_from_db()
        self.assertEqual(item.review_status, "renvoye")

        onudi = make_user("admin.onudi", perms.AGENCY_ADMIN)
        onudi.profile.organization = "ONUDI"
        onudi.profile.save()
        self.assertFalse(rules.can_remove(onudi, item))
        self.assertTrue(rules.can_remove(user("admin.fao"), item))
        self.client.force_login(onudi)
        self.assertNotContains(self.client.get("/ressources/"), "Fiche d'information de la FAO")
        self.assertEqual(self.client.post(f"/ressources/{item.pk}/retirer/").status_code, 404)

        self.client.force_login(user("admin.fao"))
        page = self.client.get("/ressources/")
        self.assertContains(page, "Renvoyée par la coordination&nbsp;: Ajoutez la date de la fiche.")
        self.client.post(f"/ressources/{item.pk}/retirer/")
        self.assertFalse(Resource.objects.filter(pk=item.pk).exists())

    def test_an_agency_cannot_remove_a_published_resource(self):
        item = Resource.objects.get(category="article")
        self.client.force_login(user("admin.fao"))
        self.assertEqual(self.client.post(f"/ressources/{item.pk}/retirer/").status_code, 403)
        self.client.force_login(user("admin"))
        self.client.post(f"/ressources/{item.pk}/retirer/")
        self.assertFalse(Resource.objects.filter(pk=item.pk).exists())

    def test_search_ignores_accents_and_capitals(self):
        self.client.force_login(user("lecteur"))
        page = self.client.get("/ressources/", {"q": "EVALUATION des cooperatives"})
        self.assertContains(page, "Évaluation des coopératives, situation de référence (exemple)")
        self.assertNotContains(page, SAMPLE)
        page = self.client.get("/ressources/", {"type": "prodoc"})
        self.assertContains(page, SAMPLE)
        self.assertNotContains(page, "Fiche d'information du programme")
        self.assertContains(self.client.get("/ressources/", {"q": "introuvable"}),
                            "Aucune ressource ne correspond à cette recherche.")


class FormTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("admin.essai", perms.ADMIN))

    def post(self, **changes):
        return self.client.post("/ressources/ajouter/", resource_post(**changes))

    def test_a_new_site_starts_with_an_empty_library(self):
        self.assertContains(self.client.get("/ressources/"), "Aucune ressource pour l'instant. Commencez par le document")
        self.client.force_login(make_user("institution.essai", perms.LECTEUR))
        self.assertContains(self.client.get("/ressources/"), "Aucune ressource pour l'instant. Le document de projet")

    def test_a_file_or_a_link_is_needed(self):
        self.assertContains(self.post(file=""), "Ajoutez un fichier ou un lien.")
        self.assertEqual(Resource.objects.count(), 0)

    def test_a_file_must_hold_what_its_name_says(self):
        self.assertContains(self.post(file=SimpleUploadedFile("rapport.pdf", b"MZ\x90\x00")),
                            "ne correspond pas à un fichier PDF")
        self.assertContains(self.post(file=SimpleUploadedFile("outil.exe", b"MZ\x90\x00")), "Formats acceptés")
        self.assertEqual(Resource.objects.count(), 0)

    def test_a_file_over_the_limit_is_refused(self):
        with patch.object(files, "MAX_SIZE", len(PDF) - 1):
            self.assertContains(self.post(), "Le fichier dépasse 20\u00a0Mo")
        self.assertEqual(Resource.objects.count(), 0)

    def test_a_powerpoint_presentation_is_accepted(self):
        self.post(category="presentation", file=SimpleUploadedFile("atelier de lancement.pptx", pptx_bytes()))
        self.assertEqual(Resource.objects.get().extension, "pptx")

    def test_only_web_links_are_accepted(self):
        self.assertContains(self.post(file="", link="ftp://exemple.org/rapport.pdf"),
                            "Le lien doit commencer par https:// ou http://")
        self.assertContains(self.post(file="", link="javascript:alert(1)"), "Saisissez une URL valide.")
        self.assertEqual(Resource.objects.count(), 0)

    def test_a_date_in_the_future_is_refused(self):
        self.assertContains(self.post(document_date="2099-01-01"), "La date ne peut pas être dans le futur.")
