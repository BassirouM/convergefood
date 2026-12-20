"""Un seul administrateur par coopérative, membres en lecture seule, accès donnés par l'administrateur."""
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils.crypto import get_random_string

from core import permissions as perms
from core.demo import run_demo_setup
from core.models import AccessRequest
from plans.models import Cooperative

MEDIA = tempfile.mkdtemp(prefix="cf-access-media-")
PENDING_PAGE = "/acces-en-attente/"
STRONG = "Riz-Paddy-2027!"
NUMBER = "+237699112233"  # la forme enregistrée du numéro tapé « 6 99 11 22 33 »


def user(username):
    return get_user_model().objects.select_related("profile").get(username=username)


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class AccessTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.esp = Cooperative.objects.get(code="ESP")
        cls.lum = Cooperative.objects.get(code="LUM")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def login(self, username):
        self.client.force_login(user(username))

    def act(self, username, target, action):
        self.login(username)
        return self.client.post(f"/acces/{user(target).pk}/{action}/")


class CooperativeRolesTests(AccessTestCase):
    def test_demo_has_one_member_with_access_and_one_waiting(self):
        self.assertEqual(user("membre.esp").profile.role, perms.MEMBRE)
        self.assertEqual(user("membre.esp").profile.cooperative, self.esp)
        self.assertIsNone(user("demande.esp").profile.cooperative)
        self.assertEqual(AccessRequest.objects.get(user=user("demande.esp")).status, AccessRequest.PENDING)
        self.assertEqual(AccessRequest.objects.get(user=user("membre.esp")).decided_by, user("coop.esp"))

    def test_only_one_administrator_per_cooperative(self):
        profile = user("membre.esp").profile
        profile.role = perms.COOPERATIVE
        with self.assertRaises(IntegrityError), transaction.atomic():
            profile.save()

    def test_member_reads_own_cooperative_and_changes_nothing(self):
        member = user("membre.esp")
        self.assertTrue(perms.has_data_access(member))
        self.assertTrue(perms.is_cooperative(member))
        self.assertEqual(list(perms.scope_cooperatives(member).values_list("code", flat=True)), ["ESP"])
        self.assertFalse(perms.can_edit_stock(member, self.esp))
        self.assertFalse(perms.stock_cooperatives(member).exists())
        self.assertFalse(perms.can_manage_access(member, self.esp))
        self.assertFalse(perms.can_view_late_list(member))
        self.login("membre.esp")
        response = self.client.get("/ma-cooperative/")
        self.assertContains(response, "Coopérative Espoir")
        self.assertContains(response, "Lecture seule")
        self.assertEqual(self.client.get("/acces/").status_code, 403)
        self.assertEqual(self.client.get("/plans/LUM/").status_code, 404)

    def test_cooperative_administrator_acts_on_own_cooperative_only(self):
        admin_esp = user("coop.esp")
        self.assertTrue(perms.is_coop_admin(admin_esp))
        self.assertTrue(perms.can_manage_access(admin_esp, self.esp))
        self.assertFalse(perms.can_manage_access(admin_esp, self.lum))
        self.assertTrue(perms.can_edit_stock(admin_esp, self.esp))
        self.assertFalse(perms.can_edit_stock(admin_esp, self.lum))
        self.assertFalse(perms.can_grant_all_cooperatives(admin_esp))
        self.assertTrue(perms.can_grant_all_cooperatives(user("admin")))

    def test_waiting_member_sees_no_data(self):
        waiting = user("demande.esp")
        self.assertFalse(perms.has_data_access(waiting))
        self.assertFalse(perms.scope_cooperatives(waiting).exists())
        self.assertFalse(perms.dashboard_cooperatives(waiting).exists())
        self.assertFalse(perms.can_view_dashboard(waiting))
        self.login("demande.esp")
        for url in ("/", "/tableau-de-bord/", "/ma-cooperative/", "/plans/ESP/", "/retards/", "/acces/"):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), PENDING_PAGE, fetch_redirect_response=False)
        response = self.client.get(PENDING_PAGE)
        self.assertContains(response, "en attente")
        self.assertContains(response, "Espoir")

    def test_account_with_access_leaves_the_waiting_page(self):
        self.login("membre.esp")
        self.assertRedirects(self.client.get(PENDING_PAGE), "/", fetch_redirect_response=False)

    def test_who_opens_the_access_page(self):
        for username, expected in (("coop.esp", 200), ("admin", 200), ("suivi.maroua", 403), ("lecteur", 403),
                                   ("agent.b", 403), ("membre.esp", 403)):
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.get("/acces/").status_code, expected)

    def test_access_page_lists_requests_of_the_cooperative(self):
        self.login("coop.esp")
        response = self.client.get("/acces/")
        self.assertContains(response, "Secrétariat de la coopérative Espoir")
        self.assertContains(response, "Membre de la coopérative Espoir")
        self.login("coop.lum")
        self.assertNotContains(self.client.get("/acces/"), "Secrétariat de la coopérative Espoir")


class AccessDecisionTests(AccessTestCase):
    def test_cooperative_administrator_accepts_a_request(self):
        response = self.act("coop.esp", "demande.esp", "accepter")
        self.assertRedirects(response, "/acces/", fetch_redirect_response=False)
        waiting = user("demande.esp")
        self.assertEqual(waiting.profile.cooperative, self.esp)
        request = AccessRequest.objects.get(user=waiting)
        self.assertEqual((request.status, request.decided_by), (AccessRequest.APPROVED, user("coop.esp")))
        self.assertTrue(perms.has_data_access(waiting))

    def test_administrator_of_another_cooperative_gets_404(self):
        self.assertEqual(self.act("coop.lum", "demande.esp", "accepter").status_code, 404)
        self.assertIsNone(user("demande.esp").profile.cooperative)

    def test_follow_up_office_cannot_give_access(self):
        self.assertEqual(self.act("suivi.maroua", "demande.esp", "accepter").status_code, 403)

    def test_refuse_then_revoke(self):
        self.act("coop.esp", "demande.esp", "refuser")
        self.assertEqual(AccessRequest.objects.get(user=user("demande.esp")).status, AccessRequest.REFUSED)
        self.assertIsNone(user("demande.esp").profile.cooperative)
        self.act("coop.esp", "membre.esp", "retirer")
        self.assertIsNone(user("membre.esp").profile.cooperative)
        self.assertFalse(perms.has_data_access(user("membre.esp")))
        self.assertEqual(AccessRequest.objects.get(user=user("membre.esp")).status, AccessRequest.REVOKED)

    def test_administrator_cannot_remove_himself(self):
        self.assertEqual(self.act("coop.esp", "coop.esp", "retirer").status_code, 404)

    def test_only_super_administrator_gives_all_cooperatives(self):
        self.assertEqual(self.act("coop.esp", "membre.esp", "toutes").status_code, 403)
        self.act("admin", "membre.esp", "toutes")
        member = user("membre.esp")
        self.assertEqual(member.profile.role, perms.LECTEUR)
        self.assertEqual(perms.scope_cooperatives(member).count(), 16)

    def test_super_administrator_names_a_new_cooperative_administrator(self):
        self.assertEqual(self.act("coop.esp", "membre.esp", "administrateur").status_code, 403)
        self.act("admin", "membre.esp", "administrateur")
        self.assertEqual(user("membre.esp").profile.role, perms.COOPERATIVE)
        self.assertEqual(user("coop.esp").profile.role, perms.MEMBRE)
        self.assertEqual(user("coop.esp").profile.cooperative, self.esp)

    def test_actions_need_a_post(self):
        self.login("coop.esp")
        self.assertEqual(self.client.get(f"/acces/{user('demande.esp').pk}/accepter/").status_code, 405)


class AccessRequestFormTests(AccessTestCase):
    def form(self, **changes):
        data = {"cooperative": self.esp.pk, "display_name": "Trésorerie", "username": "6 99 11 22 33",
                "password1": STRONG, "password2": STRONG, "site_web": ""}
        data.update(changes)
        return data

    def test_anyone_can_ask_for_access_then_waits(self):
        response = self.client.post("/demander-un-acces/", self.form())
        self.assertRedirects(response, PENDING_PAGE, fetch_redirect_response=False)
        created = user(NUMBER)
        self.assertEqual((created.profile.role, created.profile.cooperative), (perms.MEMBRE, None))
        request = AccessRequest.objects.get(user=created)
        self.assertEqual((request.cooperative, request.status), (self.esp, AccessRequest.PENDING))
        self.assertContains(self.client.get(PENDING_PAGE), "Espoir")

    def test_page_is_public_and_linked_from_login(self):
        self.assertEqual(self.client.get("/demander-un-acces/").status_code, 200)
        self.assertContains(self.client.get("/connexion/"), 'href="/demander-un-acces/"')

    def test_errors_create_nothing(self):
        cases = {
            "un nom à la place du numéro": self.form(username="tresorerie.esp"),
            "mots de passe différents": self.form(password2=get_random_string(16)),
            "mot de passe trop simple": self.form(password1="12345678", password2="12345678"),
            "coopérative inconnue": self.form(cooperative=999999),
            "robot": self.form(site_web="http://exemple.test"),
        }
        for label, data in cases.items():
            with self.subTest(label):
                response = self.client.post("/demander-un-acces/", data)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(get_user_model().objects.filter(username__in=(NUMBER, "tresorerie.esp")).exists())

    def test_a_number_that_already_has_an_account_is_refused(self):
        self.client.post("/demander-un-acces/", self.form())
        self.client.logout()

        response = self.client.post("/demander-un-acces/", self.form(username="+237 699 11 22 33"))

        self.assertContains(response, "Ce numéro a déjà un compte")
        self.assertEqual(get_user_model().objects.filter(username=NUMBER).count(), 1)

    @override_settings(ACCESS_REQUEST_LIMIT=2)
    def test_requests_are_limited_per_address(self):
        for index in range(2):
            self.client.post("/demander-un-acces/", self.form(username=f"67700110{index}"))
            self.client.logout()
        response = self.client.post("/demander-un-acces/", self.form(username="677001109"))
        self.assertEqual(response.status_code, 429)
        self.assertFalse(get_user_model().objects.filter(username="+237677001109").exists())
