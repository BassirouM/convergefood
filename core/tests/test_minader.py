"""Le MINADER a les mêmes écrans que les agences des Nations unies, en lecture seule : un compte de lecture
(profil `lecteur`), comme ceux de la FAO, de l'ONUDI, de l'UNEP et de l'UNCDF."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core import permissions as perms
from core.demo import run_demo_setup
from core.testing import close_response
from core.tests.test_permissions import MATRIX, PROFILES
from digest.services import recipients
from plans.models import Cooperative

AGENCY = "agence.fao"  # compte de lecture d'une agence des Nations unies
DASHBOARD = "/tableau-de-bord/"
# Tout ce qui modifie quelque chose : le MINADER n'a droit à aucune de ces actions.
WRITE_RIGHTS = (
    perms.can_edit_sheet, perms.can_confirm_update, perms.can_declare_progress, perms.can_verify_declaration,
    perms.can_import, perms.can_sync, perms.can_simulate, perms.can_edit_stock, perms.can_edit_prices,
    perms.can_add_sbcc, perms.can_manage_access, perms.can_grant_all_cooperatives, perms.can_send_digest,
    perms.can_share, perms.can_edit_sbcc_messages, perms.can_propose_content, perms.can_review_content,
    perms.can_reset_demo, perms.can_open_admin, perms.can_validate, perms.can_load_references,
)


def account(username):
    return get_user_model().objects.select_related("profile").get(username=username)


@override_settings(DEMO_MODE=True, DEMO_QUICK_LOGIN=True, PUBLIC_MODE=False)
class MinaderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        self.client.force_login(account("minader"))

    def test_the_demo_has_a_read_only_minader_account(self):
        profile = account("minader").profile

        self.assertEqual((profile.role, profile.organization), (perms.LECTEUR, "MINADER"))
        self.assertTrue(account("minader").is_active)

    def test_every_page_answers_as_for_a_united_nations_agency(self):
        column = PROFILES.index(AGENCY)
        for url, codes in MATRIX.items():
            with self.subTest(url=url):
                response = self.client.get(url)
                close_response(response)
                self.assertEqual(response.status_code, codes[column])

    def test_the_menu_is_the_one_of_a_united_nations_agency(self):
        mine = self.client.get(DASHBOARD)
        self.client.force_login(account(AGENCY))
        agency = self.client.get(DASHBOARD)

        self.assertEqual([item.key for item in mine.context["NAV"]], [item.key for item in agency.context["NAV"]])

    def test_no_right_to_change_anything(self):
        user = account("minader")

        for check in WRITE_RIGHTS:
            with self.subTest(right=check.__name__):
                self.assertFalse(check(user))
        self.assertFalse(perms.can_manage_documents(user, Cooperative.objects.get(code="ESP")))
        self.assertFalse(perms.can_give_code(user, account("membre.esp")))
        for scope in (perms.managed_cooperatives, perms.stock_cooperatives, perms.access_cooperatives):
            with self.subTest(scope=scope.__name__):
                self.assertFalse(scope(user).exists())

    def test_a_change_sent_anyway_is_refused(self):
        for url in ("/sbcc/messages/ajouter/", "/sbcc/conseils/ajouter/", "/sbcc/ajouter/", "/import/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {}).status_code, 403)

    def test_the_dashboard_shows_the_same_figures_as_for_the_pam(self):
        mine = self.client.get(DASHBOARD)
        self.client.force_login(account("admin"))
        pam = self.client.get(DASHBOARD)

        self.assertEqual(mine.status_code, 200)
        for name in ("coops_total", "engagements", "progress_pct", "members"):
            with self.subTest(name=name):
                self.assertEqual(getattr(mine.context["data"], name), getattr(pam.context["data"], name))
        self.assertEqual(len(mine.context["data"].late_rows), len(pam.context["data"].late_rows))

    def test_the_data_can_be_downloaded_like_an_agency(self):
        response = self.client.get(DASHBOARD, {"format": "xlsx"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response["Content-Type"])

    def test_the_monday_email_goes_to_the_minader_too(self):
        self.assertTrue(any("minader@" in address for address in recipients()))
