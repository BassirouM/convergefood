"""Qui saisit et qui valide.

Les agents de terrain consultent seulement. L'administrateur de la coopérative est le seul à mettre à jour son plan et
sa fiche ; le PAM confirme. Les agences peuvent avoir des administrateurs : ils proposent les contenus de conseil et de
sensibilisation, que le PAM valide avant toute publication.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase

from core import permissions as perms
from core.accounts import scope_label
from core.demo import run_demo_setup
from core.forms_accounts import AccountForm
from digest.services import build_weekly_digest
from plans.models import Cooperative, ProgressDeclaration
from registry.models import SheetUpdate

ACCOUNTS = ("admin", "suivi.maroua", "lecteur", "agence.fao", "admin.fao", "agent.b", "coop.esp", "membre.esp")


def user(username):
    return get_user_model().objects.get(username=username)


class FieldAgentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        self.esp = Cooperative.objects.get(code="ESP")

    def test_an_agent_follows_the_cooperatives_of_its_partner_without_acting_on_them(self):
        self.assertEqual(perms.followed_cooperatives(user("agent.a")).count(), 9)
        self.assertEqual(perms.followed_cooperatives(user("agent.b")).count(), 7)
        agent = user("agent.b")
        self.assertFalse(perms.managed_cooperatives(agent).exists())
        for check in (perms.can_edit_stock, perms.can_add_sbcc, perms.can_simulate, perms.can_confirm_update,
                      perms.can_verify_declaration):
            with self.subTest(check=check.__name__):
                self.assertFalse(check(agent, self.esp))
        self.assertFalse(perms.can_edit_prices(agent))

    def test_the_pam_confirms_the_sheet_update_of_a_cooperative(self):
        update = SheetUpdate.objects.get(cooperative=self.esp, status=SheetUpdate.PENDING)
        self.client.force_login(user("agent.b"))
        self.assertEqual(self.client.post(f"/mises-a-jour/{update.pk}/confirmer/").status_code, 403)
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post(f"/mises-a-jour/{update.pk}/confirmer/")
        self.assertRedirects(response, "/mises-a-jour/", fetch_redirect_response=False)
        update.refresh_from_db()
        self.assertEqual((update.status, update.decided_by.username), (SheetUpdate.CONFIRMED, "suivi.maroua"))

    def test_the_pam_verifies_a_progress_declaration(self):
        declaration = ProgressDeclaration.objects.filter(status=ProgressDeclaration.PENDING).first()
        self.client.force_login(user("agent.b"))
        self.assertEqual(self.client.post(f"/declarations/{declaration.pk}/confirmer/").status_code, 403)
        self.client.force_login(user("admin"))
        self.client.post(f"/declarations/{declaration.pk}/confirmer/")
        declaration.refresh_from_db()
        self.assertEqual((declaration.status, declaration.decided_by.username),
                         (ProgressDeclaration.CONFIRMED, "admin"))

    def test_only_the_cooperative_administrator_updates_its_plan_and_its_sheet(self):
        for check in (perms.can_declare_progress, perms.can_edit_sheet):
            with self.subTest(check=check.__name__):
                allowed = {name for name in ACCOUNTS if check(user(name), self.esp)}
                self.assertEqual(allowed, {"coop.esp"})

    def test_only_the_pam_confirms_what_a_cooperative_sends(self):
        for check in (perms.can_confirm_update, perms.can_verify_declaration):
            with self.subTest(check=check.__name__):
                allowed = {name for name in ACCOUNTS if check(user(name), self.esp)}
                self.assertEqual(allowed, {"admin", "suivi.maroua"})


class AgencyAdministratorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_demo_has_an_administrator_for_the_fao(self):
        account = user("admin.fao")
        self.assertEqual((account.profile.role, account.profile.organization), (perms.AGENCY_ADMIN, "FAO"))
        self.assertEqual(scope_label(account),
                         "FAO : contenus de conseil et de sensibilisation, publiés après validation de la coordination")

    def test_an_agency_administrator_reads_everything_and_changes_no_data(self):
        account, esp = user("admin.fao"), Cooperative.objects.get(code="ESP")
        self.assertTrue(perms.can_view_cooperative(account, esp))
        self.assertTrue(perms.can_view_dashboard(account))
        for check in (perms.can_edit_stock, perms.can_add_sbcc, perms.can_confirm_update, perms.can_edit_sheet,
                      perms.can_declare_progress):
            with self.subTest(check=check.__name__):
                self.assertFalse(check(account, esp))
        self.assertFalse(perms.can_edit_prices(account))

    def test_agency_administrators_propose_content_and_only_the_pam_validates_it(self):
        proposers = {name for name in ACCOUNTS if perms.can_propose_content(user(name))}
        validators = {name for name in ACCOUNTS if perms.can_review_content(user(name))}
        self.assertEqual(proposers, {"admin", "suivi.maroua", "admin.fao"})
        self.assertEqual(validators, {"admin", "suivi.maroua"})

    def test_agency_administrators_receive_the_monday_email(self):
        self.assertIn("admin.fao@example.org", " ".join(build_weekly_digest().recipients))

    def test_an_agency_administrator_belongs_to_an_agency_other_than_the_pam(self):
        base = {"role": perms.AGENCY_ADMIN, "display_name": "Administration des contenus ONUDI",
                "username": "admin.onudi", "email": "admin.onudi@example.org"}
        self.assertIn("organization", AccountForm(data={**base, "organization": ""}).errors)
        self.assertIn("organization", AccountForm(data={**base, "organization": "PAM"}).errors)
        form = AccountForm(data={**base, "organization": "ONUDI"})
        self.assertTrue(form.is_valid(), form.errors)
