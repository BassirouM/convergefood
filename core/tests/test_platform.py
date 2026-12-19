"""ConvergeFood est le socle (accueil, modules), trois régions du projet, comptes des agences."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from core.accounts import scope_label
from core.demo import run_demo_setup
from digest.services import build_weekly_digest


def user(username):
    return get_user_model().objects.get(username=username)


class PlatformHomeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_home_shows_the_three_project_regions_and_their_sub_office(self):
        self.client.force_login(user("admin"))
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        for text in ("Extrême-Nord", "Maroua", "Adamaoua", "Ngaoundéré", "Est", "Bertoua"):
            self.assertContains(response, text)
        self.assertContains(response, "Adamaoua et Est&nbsp;: aucune coopérative chargée pour l'instant.")

    def test_home_shows_the_plans_module_as_one_module_with_its_figures(self):
        self.client.force_login(user("lecteur"))
        response = self.client.get("/")
        self.assertContains(response, "Modules en service")
        self.assertContains(response, 'class="mod-name" href="/tableau-de-bord/">Plans d&#x27;engagement</a>')
        self.assertContains(response, "<dd>128</dd>")
        self.assertContains(response, "<dt>en retard</dt><dd>6</dd>")
        self.assertContains(response, "Modules prévus")
        self.assertContains(response, "Ventes groupées et contrats d&#x27;achat")

    def test_home_is_marked_in_the_main_menu(self):
        self.client.force_login(user("suivi.maroua"))
        self.assertContains(self.client.get("/"), 'class="on" aria-current="page"', count=1)

    def test_cooperative_accounts_still_open_on_their_space(self):
        self.client.force_login(user("coop.esp"))
        self.assertRedirects(self.client.get("/"), "/ma-cooperative/", fetch_redirect_response=False)

    def test_brand_is_convergefood(self):
        response = self.client.get("/connexion/")
        self.assertContains(response, "<title>Connexion – ConvergeFood</title>")
        self.assertContains(response, "<span>ConvergeFood</span>")

    def test_modules_page_lists_active_and_planned_modules(self):
        self.client.force_login(user("agence.fao"))
        response = self.client.get("/modules/")
        self.assertContains(response, "Plans d&#x27;engagement")
        self.assertContains(response, "Suivi d&#x27;un engagement")
        self.assertContains(response, "Registre des coopératives")
        self.client.force_login(user("coop.esp"))
        self.assertEqual(self.client.get("/modules/").status_code, 403)


class ProjectRegionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_region_filter_offers_the_three_project_regions(self):
        self.client.force_login(user("admin"))
        response = self.client.get("/tableau-de-bord/")
        for region in ("Extrême-Nord", "Adamaoua", "Est"):
            self.assertContains(response, f'<option value="{region}"')

    def test_region_without_cooperative_explains_where_data_comes_from(self):
        self.client.force_login(user("admin"))
        response = self.client.get("/tableau-de-bord/?region=Est")
        self.assertContains(response, "Aucune coopérative de la région Est n'est encore chargée.")
        self.assertContains(response, "sous-bureau de Bertoua")


class AgencyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_each_agency_has_a_read_only_account(self):
        for username, code in (("agence.fao", "FAO"), ("agence.onudi", "ONUDI"), ("agence.unep", "UNEP"),
                               ("agence.uncdf", "UNCDF")):
            account = user(username)
            self.assertEqual((account.profile.role, account.profile.organization), ("lecteur", code))
        self.assertEqual(scope_label(user("agence.fao")), "FAO : toutes les coopératives, lecture seule")
        self.assertEqual(user("admin").profile.organization, "PAM")

    def test_agencies_receive_the_monday_email(self):
        recipients = " ".join(build_weekly_digest().recipients)
        for username in ("suivi.maroua", "agence.fao", "agence.onudi", "agence.unep", "agence.uncdf"):
            self.assertIn(f"{username}@example.org", recipients)
        for username in ("lecteur", "agent.a", "coop.esp", "admin"):
            self.assertNotIn(f"{username}@example.org", recipients)

    def test_agency_sees_the_dashboard_and_downloads_the_data(self):
        self.client.force_login(user("agence.unep"))
        self.assertEqual(self.client.get("/tableau-de-bord/").status_code, 200)
        export = self.client.get("/tableau-de-bord/?format=xlsx")
        self.assertEqual(export.status_code, 200)
        self.assertIn("spreadsheetml", export["Content-Type"])

    def test_agency_changes_nothing(self):
        self.client.force_login(user("agence.uncdf"))
        for url in ("/acces/", "/import/", "/kobo/synchronisation/"):
            self.assertIn(self.client.get(url).status_code, (403, 404), url)
