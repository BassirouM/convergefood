"""Tableau de bord, filtres, graphiques, exports Excel, droits."""
import io
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from openpyxl import load_workbook

from core.demo import load_expected, run_demo_setup
from core.templatetags.fr import NBSP

MEDIA = tempfile.mkdtemp(prefix="cf-dash-tests-")
PARTNER_B = ("UNT", "HAR", "REU", "REN", "ESP", "PRG", "AVE")


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.expected = load_expected()["plans"]

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def login(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    def test_suivi_sees_the_expected_figures(self):
        self.login("suivi.maroua")
        response = self.client.get("/tableau-de-bord/")
        data = response.context["data"]
        self.assertEqual((data.plans_loaded, data.coops_total, data.progress_pct), (16, 16, 42))
        self.assertEqual((len(data.late_rows), data.late_coops, len(data.no_visit_rows)), (6, 5, 2))
        self.assertContains(response, "16 plans chargés sur 16 coopératives")
        self.assertContains(response, "54 engagements réalisés sur 128")
        self.assertContains(response, f"42{NBSP}%")
        self.assertContains(response, "dans 5 coopératives")
        self.assertContains(response, "297 soumissions")
        self.assertContains(response, "Ces deux coopératives ont aussi des engagements en retard.")

    def test_filter_bar_lists_the_spec_filters(self):
        self.login("lecteur")
        response = self.client.get("/tableau-de-bord/")
        labels = [field["label"] for field in response.context["filters"].fields()]
        self.assertEqual(labels, ["Région", "Département", "Commune", "Filière", "Partenaire", "Coopérative", "Domaine", "Mois"])
        for region in ("Extrême-Nord", "Adamaoua", "Est"):  # les trois régions du projet
            self.assertContains(response, f'<option value="{region}">{region}</option>', html=True)
        self.assertContains(response, '<option value="">avril 2027</option>', html=True)

    def test_each_cooperative_shows_one_parcel_per_commitment(self):
        self.login("lecteur")
        response = self.client.get("/tableau-de-bord/")
        rows = response.context["field_rows"]
        expected = self.expected["avancement_par_cooperative"]
        self.assertEqual(len(rows), 16)
        for row in rows:
            with self.subTest(cooperative=row["code"]):
                self.assertEqual(len(row["cells"]), expected[row["code"]]["engagements"])
                self.assertEqual(sum(1 for css, _fill in row["cells"] if css == "done"), expected[row["code"]]["realises"])
        self.assertContains(response, 'class="fplots"', count=16)
        self.assertContains(response, "5 sur 7")  # Unité : 7 engagements
        self.assertContains(response, "6 sur 10")  # Paix : 10 engagements
        self.assertContains(response, "Chaque engagement compte une fois")
        self.assertEqual([row["code"] for row in rows if row["low"]], ["SOL", "AVE"])  # moins de 25 %

    def test_states_and_trend_are_readable_without_the_charts(self):
        self.login("lecteur")
        response = self.client.get("/tableau-de-bord/")
        self.assertContains(response, f"128 engagements{NBSP}: 54 réalisés, 52 en cours, 6 en retard, 16 pas commencés.")
        self.assertContains(response, 'role="img"', count=2)  # barre des états et courbe de l'évolution
        self.assertContains(response, "Voir les données", count=1)
        self.assertContains(response, f"42{NBSP}% au 19 avril, contre 27{NBSP}% au 31 mars.")
        self.assertContains(response, "18 sur 33")  # Pratiques
        self.assertContains(response, "4 sur 18")  # Nutrition

    def test_what_to_watch_names_the_cooperatives(self):
        self.login("lecteur")
        response = self.client.get("/tableau-de-bord/")
        self.assertContains(response, "engagements en retard dans 5 coopératives")
        self.assertContains(response, "Avenir, Entente, Espoir, Progrès et Solidarité")
        self.assertContains(response, "Solidarité (49 jours), Avenir (48 jours)")
        self.assertContains(response, "engagements arrivent à échéance d'ici le 3 mai")

    def test_partner_filter_recomputes_everything(self):
        self.login("suivi.maroua")
        response = self.client.get("/tableau-de-bord/", {"partenaire": "B"})
        data = response.context["data"]
        rows = [self.expected["avancement_par_cooperative"][code] for code in PARTNER_B]
        done, total = sum(row["realises"] for row in rows), sum(row["engagements"] for row in rows)
        self.assertEqual((data.plans_loaded, data.coops_total), (7, 7))
        self.assertEqual(data.progress_pct, round(100 * done / total))
        self.assertEqual((len(data.late_rows), data.late_coops, len(data.no_visit_rows)), (4, 3, 1))
        self.assertContains(response, "Partenaire B")
        self.assertContains(response, "Réinitialiser")

    def test_month_filter(self):
        self.login("suivi.maroua")
        response = self.client.get("/tableau-de-bord/", {"mois": "2027-03"})
        self.assertEqual(response.context["data"].progress_pct, 27)
        self.assertContains(response, "Situation au 31 mars 2027 (fin du mois)")

    def test_filters_without_result(self):
        self.login("suivi.maroua")
        response = self.client.get("/tableau-de-bord/", {"partenaire": "A", "cooperative": "ESP"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aucun résultat avec ces filtres.")
        self.assertContains(response, "Réinitialiser les filtres")

    def test_unknown_filter_values_are_ignored(self):
        self.login("suivi.maroua")
        response = self.client.get("/tableau-de-bord/", {"partenaire": "Z", "mois": "2030-01"})
        self.assertEqual(response.context["data"].coops_total, 16)
        self.assertEqual(response.context["filters"].values, {})

    def test_late_export_has_six_rows(self):
        self.login("agent.a")
        response = self.client.get("/retards/", {"format": "xlsx"})
        self.assertEqual(response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        sheet = load_workbook(io.BytesIO(response.content)).active
        self.assertEqual(sheet.max_row - 1, 6)
        self.assertEqual(sheet.cell(row=2, column=3).value, "AVE-06")

    def test_late_page_with_filters(self):
        self.login("lecteur")
        response = self.client.get("/retards/", {"partenaire": "B"})
        self.assertEqual(len(response.context["data"].late_rows), 4)
        self.assertContains(response, "4 engagements en retard dans 3 coopératives")

    def test_filtered_dashboard_export(self):
        self.login("lecteur")
        response = self.client.get("/tableau-de-bord/", {"partenaire": "B", "format": "xlsx"})
        workbook = load_workbook(io.BytesIO(response.content))
        self.assertEqual(workbook.sheetnames, ["Synthèse", "Coopératives", "Engagements", "Retards", "Domaines", "Évolution"])
        self.assertEqual(workbook["Coopératives"].max_row - 1, 7)
        self.assertEqual(workbook["Engagements"].max_row - 1, 58)

    def test_five_profiles_can_open_the_dashboard(self):
        for username in ("admin", "suivi.maroua", "lecteur", "agent.a", "coop.esp"):
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.get("/tableau-de-bord/").status_code, 200)

    def test_cooperative_account_cannot_export_or_list_late(self):
        self.login("coop.esp")
        response = self.client.get("/tableau-de-bord/")
        self.assertNotContains(response, "Exporter (Excel)")
        self.assertNotContains(response, "Télécharger les données")
        self.assertEqual(self.client.get("/tableau-de-bord/", {"format": "xlsx"}).status_code, 403)
        self.assertEqual(self.client.get("/retards/").status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get("/tableau-de-bord/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/connexion/"))

    def test_sync_button_returns_to_the_dashboard(self):
        self.login("suivi.maroua")
        response = self.client.post("/synchronisation/", {"next": "/tableau-de-bord/?partenaire=B"})
        self.assertRedirects(response, "/tableau-de-bord/?partenaire=B")
