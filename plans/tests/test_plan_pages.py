"""Liste des plans, plan d'une coopérative, détail d'un engagement, visites, photos protégées."""
import html
import io
import re
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils.html import strip_tags
from openpyxl import load_workbook

from core.demo import run_demo_setup
from core.testing import close_response
from plans.models import FollowUp

MEDIA = tempfile.mkdtemp(prefix="cf-plan-tests-")


def page_text(response) -> str:
    """Texte visible de la page, espaces (insécables compris) ramenés à un seul."""
    return " ".join(html.unescape(strip_tags(response.content.decode())).split())


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class PlanPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def login(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    # --- plan d'une coopérative -------------------------------------------------------------------

    def test_plan_page_shows_progress(self):
        self.login("suivi.maroua")
        response = self.client.get("/plans/ESP/")
        self.assertEqual(response.status_code, 200)
        text = page_text(response)
        self.assertEqual(response.context["plan"].pct, 38)
        self.assertIn("38 %", text)
        self.assertIn("3 sur 8 réalisés", text)
        self.assertIn("Yagoua", text)

    def test_plan_groups_and_row_details(self):
        self.login("lecteur")
        response = self.client.get("/plans/ESP/")
        groups = [(group["label"], len(group["rows"])) for group in response.context["groups"]]
        self.assertEqual(groups, [("En retard", 1), ("En cours", 3), ("Pas commencé", 1), ("Réalisés", 3)])
        text = page_text(response)
        for fragment in ("En retard de 19 jours", "Gouvernance, échéance le 31 mars", "1 sur 2",
                         "Femmes et jeunes, avant le 30 avril", "30 % sur 50 %", "6,5 t sur 10 t", "0 sur 3",
                         "Nutrition, avant le 31 mai"):
            self.assertIn(fragment, text)
        self.assertNotIn("1 sur 2 femmes", text)  # l'unité « femmes » n'est écrite que sur la page de détail
        self.assertContains(response, 'href="/engagements/ESP-07/"')

    def test_done_group_is_folded(self):
        self.login("lecteur")
        response = self.client.get("/plans/ESP/")
        self.assertRegex(response.content.decode(), r'<details class="grp-fold">\s*<summary class="grp done"')

    # --- détail d'un engagement ------------------------------------------------------------------------

    def test_commitment_detail(self):
        self.login("suivi.maroua")
        response = self.client.get("/engagements/ESP-07/")
        self.assertEqual(response.status_code, 200)
        text = page_text(response)
        for fragment in ("6,5 t sur 10 t", "Il reste 3,5 t avant le 30 juin.", "30 juin 2027, dans 72 jours",
                         "Responsable commercial", "Agent du partenaire B"):
            self.assertIn(fragment, text)
        positions = [text.index(day) for day in ("15 avril", "12 mars", "10 février")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(len(response.context["visits"]), 3)
        self.assertIn("Livraison de 4,5 t à un acheteur de Maroua.", text)

    def test_late_commitment_due_text(self):
        self.login("lecteur")
        text = page_text(self.client.get("/engagements/ESP-04/"))
        self.assertIn("31 mars 2027, en retard de 19 jours", text)

    def test_unit_written_once_on_detail_page(self):
        self.login("lecteur")
        text = page_text(self.client.get("/engagements/ESP-05/"))
        self.assertIn("1 sur 2 femmes", text)
        self.assertIn("Il reste 1 femme avant le 30 avril.", text)

    def test_unknown_commitment_is_404(self):
        self.login("lecteur")
        self.assertEqual(self.client.get("/engagements/XXX-99/").status_code, 404)

    # --- visites --------------------------------------------------------------------------------------

    def test_visits_tab_lists_visits_most_recent_first(self):
        self.login("agent.b")
        response = self.client.get("/plans/ESP/visites/")
        self.assertEqual(response.status_code, 200)
        visits = response.context["visits"]
        self.assertEqual(len(visits), FollowUp.objects.filter(commitment__plan__cooperative__code="ESP").count())
        dates = [visit.visit_date for visit in visits]
        self.assertEqual(dates, sorted(dates, reverse=True))

    # --- photos protégées ------------------------------------------------------------------------------

    def photo_url(self):
        followup = FollowUp.objects.get(kobo_id=41730288)
        self.assertTrue(followup.photo)
        return followup.photo.url

    def test_photo_is_served_to_allowed_accounts(self):
        url = self.photo_url()
        self.assertTrue(url.startswith("/media/preuves/"))
        for username in ("suivi.maroua", "coop.esp"):
            with self.subTest(username=username):
                self.login(username)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "image/jpeg")  # copie réduite, gardée en JPEG
                self.assertIn("private", response["Cache-Control"])
                close_response(response)

    def test_photo_is_hidden_from_other_cooperatives(self):
        url = self.photo_url()
        self.login("coop.lum")
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_media_rejects_unknown_files(self):
        self.login("admin")
        for url in ("/media/preuves/inconnu.png", "/media/../.env", "/media/kobo-simule/x.png", "/media/autre/x.png"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_photo_requires_login(self):
        response = self.client.get(self.photo_url())
        self.assertEqual(response.status_code, 302)

    # --- périmètre ---------------------------------------------------------------------------------------

    def test_other_cooperative_gets_404(self):
        self.login("coop.lum")
        self.assertEqual(self.client.get("/plans/ESP/").status_code, 404)
        self.assertEqual(self.client.get("/engagements/ESP-07/").status_code, 404)
        self.assertEqual(self.client.get("/plans/ESP/visites/").status_code, 404)

    def test_cooperative_sees_its_own_plan(self):
        self.login("coop.esp")
        self.assertEqual(self.client.get("/plans/ESP/").status_code, 200)
        self.assertEqual(self.client.get("/engagements/ESP-07/").status_code, 200)

    # --- liste des plans -----------------------------------------------------------------------------------

    def test_plans_list_sorted_by_progress(self):
        self.login("lecteur")
        response = self.client.get("/plans/")
        rows = response.context["rows"]
        self.assertEqual(len(rows), 16)
        self.assertEqual((rows[0].cooperative.name, rows[-1].cooperative.name), ("Unité", "Avenir"))
        self.assertEqual([row.pct for row in rows], sorted((row.pct for row in rows), reverse=True))
        self.assertContains(response, 'href="/plans/ESP/"')

    def test_plans_list_filters_and_search(self):
        self.login("agent.a")
        self.assertEqual(len(self.client.get("/plans/", {"partenaire": "B"}).context["rows"]), 7)
        rows = self.client.get("/plans/", {"q": "Yagoua"}).context["rows"]
        self.assertEqual([row.cooperative.code for row in rows], ["HAR", "ESP"])  # les deux coopératives de Yagoua
        rows = self.client.get("/plans/", {"q": "démonstrations culinaires"}).context["rows"]
        self.assertIn("ESP", [row.cooperative.code for row in rows])
        response = self.client.get("/plans/", {"partenaire": "A", "cooperative": "ESP"})
        self.assertContains(response, "Aucun résultat avec ces filtres.")

    def test_plans_list_export(self):
        self.login("lecteur")
        response = self.client.get("/plans/", {"partenaire": "B", "format": "xlsx"})
        sheet = load_workbook(io.BytesIO(response.content)).active
        self.assertEqual(sheet.max_row - 1, 7)

    def test_cooperative_account_has_no_plans_list(self):
        self.login("coop.esp")
        self.assertEqual(self.client.get("/plans/").status_code, 403)

    def test_dashboard_links_to_plans(self):
        self.login("lecteur")
        content = self.client.get("/tableau-de-bord/").content.decode()
        self.assertTrue(re.search(r'<a href="/plans/ESP/"', content))
