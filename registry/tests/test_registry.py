"""La fiche de la coopérative. Son administrateur la met à jour, le PAM la confirme, puis la fiche confirmée part
aussi dans Kobo. Les agents et les membres lisent seulement ; les agences ne voient rien."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from core import permissions as perms
from core.demo import run_demo_setup
from kobo.models import KoboExchange
from plans.models import Cooperative
from registry import services
from registry.models import CooperativeSheet, Diagnostic, MaturityAssessment, SheetUpdate


def user(username):
    return get_user_model().objects.get(username=username)


def sheet_post(cooperative, **changes):
    """Les valeurs actuelles de la fiche, telles que le formulaire les montre, avec les changements demandés."""
    data = {key: "" if value is None else value.isoformat() if hasattr(value, "isoformat") else value
            for key, value in services.form_initial(cooperative).items()}
    data["note"] = ""
    data.update(changes)
    return data


class CooperativeSheetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_home_figures_agree_with_their_number(self):
        from registry.services import home_summary
        figures = [(figure.value, figure.label) for figure in home_summary(user("suivi.maroua")).figures]
        self.assertEqual(figures, [(16, "fiches"), (1, "à confirmer"), (1, "confirmée")])

    def setUp(self):
        self.esp = Cooperative.objects.get(code="ESP")
        self.lum = Cooperative.objects.get(code="LUM")

    def login(self, username):
        self.client.force_login(user(username))

    # --- espace coopérative ----------------------------------------------------------------------

    def test_cooperative_space_opens_on_the_cooperative_and_lists_its_modules(self):
        self.login("coop.esp")
        response = self.client.get("/ma-cooperative/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Fiche de la coopérative")
        self.assertContains(response, "<dt>Membres</dt><dd>50</dd>", html=True)
        self.assertContains(response, 'href="/ma-cooperative/plan/"')
        self.assertContains(response, "Plan d&#x27;engagement")
        self.assertContains(response, "Mon plan")  # onglet du plan, toujours là

    def test_the_plan_has_its_own_tab(self):
        self.login("coop.esp")
        self.assertContains(self.client.get("/ma-cooperative/plan/"), "3 sur 8 réalisés")

    def test_member_reads_the_sheet_and_cannot_change_it(self):
        self.login("membre.esp")
        response = self.client.get("/ma-cooperative/")
        self.assertContains(response, "Fiche de la coopérative")
        self.assertNotContains(response, 'href="/ma-cooperative/fiche/"')
        self.assertEqual(self.client.get("/ma-cooperative/fiche/").status_code, 403)
        self.assertEqual(self.client.post("/ma-cooperative/fiche/", sheet_post(self.esp, members=99)).status_code, 403)

    # --- proposition par l'administrateur de la coopérative ---------------------------------------------

    def test_admin_proposes_an_update_that_waits_for_the_agent(self):
        self.login("coop.lum")
        response = self.client.post("/ma-cooperative/fiche/", sheet_post(self.lum, members=68, note="Trois adhésions."))
        self.assertRedirects(response, "/ma-cooperative/", fetch_redirect_response=False)
        update = SheetUpdate.objects.get(cooperative=self.lum, status=SheetUpdate.PENDING)
        self.assertEqual(update.changes, {"members": [65, 68]})
        self.assertEqual(update.proposed_by.username, "coop.lum")
        self.lum.refresh_from_db()
        self.assertEqual(self.lum.members, 65)  # rien ne change avant la confirmation de la coordination
        self.assertContains(self.client.get("/ma-cooperative/"), "en attente de confirmation")

    def test_a_proposal_without_change_is_refused(self):
        self.login("coop.lum")
        response = self.client.post("/ma-cooperative/fiche/", sheet_post(self.lum))
        self.assertContains(response, "Aucun changement")
        self.assertFalse(SheetUpdate.objects.filter(cooperative=self.lum, status=SheetUpdate.PENDING).exists())

    def test_women_cannot_outnumber_members(self):
        self.login("coop.lum")
        response = self.client.post("/ma-cooperative/fiche/", sheet_post(self.lum, women_members=80))
        self.assertContains(response, "ne peut pas dépasser le nombre de membres")

    def test_one_update_at_a_time(self):
        self.login("coop.esp")  # Espoir a déjà une mise à jour en attente (démonstration)
        self.assertRedirects(self.client.get("/ma-cooperative/fiche/"), "/ma-cooperative/", fetch_redirect_response=False)

    # --- confirmation par la coordination ------------------------------------------------------------------------

    def test_the_pam_confirms_and_the_sheet_is_updated_and_sent_to_kobo(self):
        update = SheetUpdate.objects.get(cooperative=self.esp, status=SheetUpdate.PENDING)
        self.login("suivi.maroua")
        response = self.client.post(f"/mises-a-jour/{update.pk}/confirmer/")
        self.assertRedirects(response, "/mises-a-jour/", fetch_redirect_response=False)
        update.refresh_from_db()
        self.esp.refresh_from_db()
        self.assertEqual(update.status, SheetUpdate.CONFIRMED)
        self.assertEqual(update.decided_by.username, "suivi.maroua")
        self.assertEqual((self.esp.members, self.esp.women_members, self.esp.sheet.young_members), (53, 18, 13))
        self.assertTrue(KoboExchange.objects.filter(direction=KoboExchange.WRITE, form="fiche").exists())
        self.login("suivi.maroua")
        self.assertContains(self.client.get("/mises-a-jour/"), "Espoir")

    def test_only_the_pam_confirms(self):
        update = SheetUpdate.objects.get(cooperative=self.esp, status=SheetUpdate.PENDING)
        expected = {"agent.a": 403, "agent.b": 403, "coop.esp": 403, "agence.fao": 403, "admin.fao": 403}
        for username, status in expected.items():
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.post(f"/mises-a-jour/{update.pk}/confirmer/").status_code, status)
        update.refresh_from_db()
        self.assertEqual(update.status, SheetUpdate.PENDING)

    def test_the_pam_sends_back_with_a_remark_that_the_cooperative_reads(self):
        update = SheetUpdate.objects.get(cooperative=self.esp, status=SheetUpdate.PENDING)
        self.login("suivi.maroua")
        self.client.post(f"/mises-a-jour/{update.pk}/renvoyer/", {"remarque": ""})
        update.refresh_from_db()
        self.assertEqual(update.status, SheetUpdate.PENDING)  # une remarque est obligatoire
        self.client.post(f"/mises-a-jour/{update.pk}/renvoyer/", {"remarque": "Joindre la liste des nouveaux membres."})
        update.refresh_from_db()
        self.assertEqual(update.status, SheetUpdate.RETURNED)
        self.login("coop.esp")
        self.assertContains(self.client.get("/ma-cooperative/"), "Joindre la liste des nouveaux membres.")

    # --- qui voit les mises à jour -------------------------------------------------------------------

    def test_who_sees_the_updates_page(self):
        expected = {"admin": 200, "suivi.maroua": 200, "agent.b": 200, "agence.fao": 403, "lecteur": 403,
                    "coop.esp": 403, "membre.esp": 403}
        for username, status in expected.items():
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.get("/mises-a-jour/").status_code, status)

    def test_agent_sees_only_the_cooperatives_of_its_partner(self):
        self.login("agent.a")
        response = self.client.get("/mises-a-jour/")
        shown = {row["update"].cooperative.code for row in response.context["pending"] + response.context["history"]}
        self.assertEqual(shown, {"LUM"})  # Espoir et Réussite sont suivies par le partenaire B

    def test_demo_has_one_update_in_each_state(self):
        states = dict(SheetUpdate.objects.values_list("cooperative__code", "status"))
        self.assertEqual(states, {"ESP": SheetUpdate.PENDING, "LUM": SheetUpdate.CONFIRMED,
                                  "REU": SheetUpdate.RETURNED})
        self.assertEqual(Cooperative.objects.filter(sheet__isnull=False).count(), 16)

    def test_in_the_demo_only_the_pam_decides_sheets_and_the_administrator_records_profiles(self):
        deciders = [update.decided_by for update in SheetUpdate.objects.exclude(status=SheetUpdate.PENDING)]
        confirmers = [sheet.confirmed_by for sheet in CooperativeSheet.objects.all()]
        for account in deciders + confirmers:
            self.assertIsNotNone(account)
            self.assertTrue(perms.can_confirm_update(account), account.username)
        recorders = set(MaturityAssessment.objects.values_list("recorded_by__username", flat=True))
        writers = set(Diagnostic.objects.values_list("updated_by__username", flat=True))
        self.assertEqual((recorders, writers), ({"admin"}, {"admin"}))

    def test_platform_home_counts_the_updates_to_confirm(self):
        self.login("admin")
        response = self.client.get("/")
        self.assertContains(response, "Registre des coopératives")
        self.assertContains(response, "<dt>à confirmer</dt><dd>1</dd>", html=True)
