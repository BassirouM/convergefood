"""« Comptes et accès ». L'administrateur d'une coopérative ajoute lui-même un membre ; le super administrateur
crée tout compte, le désactive ou le réactive. Un compte créé reçoit un code de premier accès, montré une seule fois."""
import re
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from core import access, identifiers
from core import permissions as perms
from core.demo import run_demo_setup
from core.models import AccessRequest, OneTimeCode, UserProfile
from plans.models import Cooperative, Partner

MEDIA = tempfile.mkdtemp(prefix="cf-comptes-media-")
ADD_PAGE = "/acces/ajouter/"
ACCESS_PAGE = "/acces/"
SHOWN_CODE = re.compile(r'class="code-value"[^>]*>(\d{3})\s(\d{3})<')
PASSWORD = "Arachide-Grillee-2027"


def account(username):
    return get_user_model().objects.select_related("profile").get(username=username)


def listed(username: str) -> str:
    return f'<span class="acc-id">{username}</span>'


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, PUBLIC_MODE=False, KOBO_MODE="mock")
class AccountsTestCase(TestCase):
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
        self.client.force_login(account(username))

    def add(self, giver, **data):
        self.login(giver)
        return self.client.post(ADD_PAGE, data)

    def first_access(self, response, username):
        """Le code montré après la création : la personne choisit son mot de passe et sa session s'ouvre."""
        code = "".join(SHOWN_CODE.search(response.content.decode()).groups())
        self.client.logout()
        return self.client.post("/code/", {"username": username, "code": code, "password1": PASSWORD,
                                           "password2": PASSWORD})


class MemberAddedByTheCooperativeTests(AccountsTestCase):
    def test_the_members_page_offers_to_add_a_member(self):
        self.login("coop.esp")

        self.assertContains(self.client.get(ACCESS_PAGE), f'href="{ADD_PAGE}"')

    def test_the_form_asks_only_what_a_member_needs(self):
        self.login("coop.esp")

        page = self.client.get(ADD_PAGE)

        for name in ("display_name", "username", "email"):
            self.assertContains(page, f'name="{name}"')
        for name in ("role", "cooperative", "partner", "organization", "kobo_username"):
            self.assertNotContains(page, f'name="{name}"')

    def test_an_added_member_reads_the_cooperative_after_the_first_access_code(self):
        response = self.add("coop.esp", display_name="Secrétariat", username="6 77 00 11 22", email="")

        self.assertContains(response, "Compte créé")
        self.assertContains(response, "Membre de la coopérative Espoir, en lecture seule.")
        self.assertIn("no-store", response["Cache-Control"])
        member = account("+237677001122")
        self.assertEqual((member.profile.role, member.profile.cooperative), (perms.MEMBRE, self.esp))
        self.assertEqual(member.profile.display_name, "Secrétariat")
        self.assertFalse(member.has_usable_password())
        decision = AccessRequest.objects.get(user=member)
        self.assertEqual((decision.status, decision.decided_by), (AccessRequest.APPROVED, account("coop.esp")))
        self.assertEqual(self.first_access(response, "677 00 11 22").status_code, 302)
        self.assertTrue(perms.has_data_access(account("+237677001122")))

    def test_an_address_is_kept_when_given(self):
        self.add("coop.esp", display_name="Trésorerie adjointe", username="677001133", email="tresor2@example.org")

        self.assertEqual(account("+237677001133").email, "tresor2@example.org")

    def test_the_cooperative_administrator_cannot_choose_another_profile_or_cooperative(self):
        self.add("coop.esp", display_name="Essai", username="677001144", role=perms.SUIVI, cooperative=self.lum.pk)

        created = account("+237677001144")
        self.assertEqual((created.profile.role, created.profile.cooperative), (perms.MEMBRE, self.esp))

    def test_a_taken_or_bad_identifier_creates_nothing(self):
        get_user_model().objects.create_user("+237677009900")
        before = get_user_model().objects.count()
        cases = (("677 00 99 00", "a déjà un compte"), ("+237 677 00 99 00", "a déjà un compte"),
                 ("membre2.esp", "numéro de téléphone complet"), ("6 77 00 11", "numéro de téléphone complet"),
                 ("membre2@exemple.org", "numéro de téléphone complet"))
        for username, error in cases:
            with self.subTest(username=username):
                response = self.add("coop.esp", display_name="Essai", username=username)

                self.assertContains(response, error)
        self.assertContains(self.add("coop.esp", display_name="", username="677001155"), "Écrivez le nom ou la fonction")
        self.assertContains(self.add("coop.esp", display_name="Essai", username="677001166", email="pas-une-adresse"),
                            "Écrivez une adresse électronique complète")
        self.assertEqual(get_user_model().objects.count(), before)

    def test_who_opens_the_page(self):
        cases = (("coop.esp", 200), ("admin", 200), ("suivi.maroua", 403), ("agence.fao", 403), ("agent.a", 403),
                 ("membre.esp", 403))
        for username, status in cases:
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.get(ADD_PAGE).status_code, status)


class AccountCreatedByTheSuperAdministratorTests(AccountsTestCase):
    def test_the_form_asks_the_profile_and_its_details(self):
        self.login("admin")

        page = self.client.get(ADD_PAGE)

        for name in ("role", "display_name", "username", "email", "cooperative", "partner", "organization",
                     "kobo_username"):
            self.assertContains(page, f'name="{name}"')
        self.assertNotContains(page, f'value="{perms.ADMIN}"')

    def test_each_profile_gets_what_it_needs(self):
        partner = Partner.objects.get(code="B")
        cases = [
            {"role": perms.SUIVI, "username": "Ngaoundere@exemple.org", "display_name": "Sous-bureau de Ngaoundéré"},
            {"role": perms.LECTEUR, "username": "bailleur@bid.exemple.org", "display_name": "Banque de développement"},
            {"role": perms.LECTEUR, "username": "maroua@fao.exemple.org", "display_name": "FAO Maroua",
             "organization": "FAO"},
            {"role": perms.LECTEUR, "username": "maroua@minader.exemple.org", "display_name": "Délégation du MINADER",
             "organization": "MINADER"},
            {"role": perms.AGENT, "username": "agent.c@ong.exemple.org", "display_name": "Agent du partenaire B",
             "partner": partner.pk, "kobo_username": "agent_c"},
            {"role": perms.MEMBRE, "username": "6 55 00 11 33", "display_name": "Trésorerie", "cooperative": self.lum.pk},
        ]
        for data in cases:
            with self.subTest(role=data["role"], username=data["username"]):
                response = self.add("admin", **data)

                self.assertContains(response, "Compte créé")
                created = account(identifiers.normalize(data["username"]))
                self.assertEqual(created.profile.role, data["role"])
                self.assertFalse(created.has_usable_password())
                self.assertTrue(OneTimeCode.objects.filter(user=created).exists())
        self.assertContains(self.add("admin", role=perms.AGENT, username="655 00 11 22", display_name="Agent D",
                                     partner=partner.pk), "Agent de terrain du partenaire B, en consultation.")
        self.assertEqual(account("maroua@fao.exemple.org").profile.organization, "FAO")
        self.assertEqual(account("maroua@fao.exemple.org").email, "maroua@fao.exemple.org")
        self.assertEqual(account("maroua@minader.exemple.org").profile.organization, "MINADER")
        self.assertContains(self.add("admin", role=perms.LECTEUR, username="garoua@minader.exemple.org",
                                     display_name="Délégation régionale", organization="MINADER"),
                            "Agence ou institution (MINADER), en lecture seule.")
        agent = account("agent.c@ong.exemple.org").profile
        self.assertEqual((agent.partner, agent.kobo_username), (partner, "agent_c"))
        self.assertEqual(account("+237655001133").profile.cooperative, self.lum)
        self.assertIsNone(account("ngaoundere@exemple.org").profile.cooperative)

    def test_details_of_another_profile_are_not_kept(self):
        self.add("admin", role=perms.SUIVI, username="bertoua@exemple.org", display_name="Sous-bureau de Bertoua",
                 cooperative=self.lum.pk, partner=Partner.objects.get(code="A").pk, organization="FAO")

        profile = account("bertoua@exemple.org").profile
        self.assertEqual((profile.cooperative, profile.partner, profile.organization), (None, None, ""))

    def test_missing_details_are_explained_and_nothing_is_created(self):
        before = get_user_model().objects.count()
        cases = [
            ({"role": perms.AGENT, "username": "agent.x@exemple.org", "display_name": "Agent"}, "Choisissez le partenaire"),
            ({"role": perms.MEMBRE, "username": "655009901", "display_name": "Membre"}, "Choisissez la coopérative"),
            ({"role": perms.COOPERATIVE, "username": "655009902", "display_name": "Présidence",
              "cooperative": self.esp.pk}, "a déjà un administrateur"),
            ({"role": perms.ADMIN, "username": "admin.x@exemple.org", "display_name": "Administration"},
             "Choisissez le profil"),
            ({"username": "rien.x@exemple.org", "display_name": "Sans profil"}, "Choisissez le profil"),
            ({"role": perms.MEMBRE, "username": "membre.x@exemple.org", "display_name": "Membre",
              "cooperative": self.lum.pk}, "Une coopérative se connecte avec un numéro de téléphone"),
            ({"role": perms.SUIVI, "username": "655009903", "display_name": "Sous-bureau"},
             "se connecte avec une adresse de courriel"),
        ]
        for data, error in cases:
            with self.subTest(error=error):
                self.assertContains(self.add("admin", **data), error)
        self.assertEqual(get_user_model().objects.count(), before)

    def test_a_cooperative_without_administrator_gets_one(self):
        UserProfile.objects.filter(user__username="coop.esp").update(role=perms.MEMBRE)

        response = self.add("admin", role=perms.COOPERATIVE, username="655001144", display_name="Présidence",
                            cooperative=self.esp.pk)

        self.assertContains(response, "Compte créé")
        self.assertTrue(perms.is_coop_admin(account("+237655001144")))
        self.assertEqual(self.first_access(response, "6 55 00 11 44").status_code, 302)


class AccountListTests(AccountsTestCase):
    def test_the_super_administrator_sees_every_account(self):
        self.login("admin")

        page = self.client.get(ACCESS_PAGE)

        for username in ("suivi.maroua", "agence.fao", "lecteur", "agent.a", "coop.esp", "membre.esp", "coop.vic"):
            self.assertContains(page, listed(username))
        self.assertContains(page, f'href="{ADD_PAGE}"')
        self.assertContains(page, "Créer un compte")

    def test_each_staff_group_holds_only_its_own_profile(self):
        groups = {label: {user.username for user in users} for label, users in access.staff_groups()}

        self.assertEqual(groups["Agents des partenaires"], {"agent.a", "agent.b"})
        self.assertIn("agence.fao", groups["Agences et institutions"])
        self.assertIn("minader", groups["Agences et institutions"])
        self.assertNotIn("agence.fao", groups["Sous-bureau"])
        for usernames in groups.values():
            self.assertNotIn("coop.esp", usernames)
            self.assertNotIn("membre.esp", usernames)

    def test_a_disabled_member_gets_no_access_decision(self):
        member = account("membre.esp")
        member.is_active = False
        member.save(update_fields=["is_active"])
        self.login("admin")

        page = self.client.get(ACCESS_PAGE)

        self.assertNotContains(page, f'action="/acces/{member.pk}/retirer/"')
        self.assertContains(page, f'action="/acces/compte/{member.pk}/reactiver/"')

    def test_search_narrows_the_list(self):
        self.login("admin")

        page = self.client.get(ACCESS_PAGE, {"q": "Agent"})

        self.assertContains(page, listed("agent.a"))
        self.assertContains(page, listed("agent.b"))
        self.assertNotContains(page, listed("coop.esp"))
        self.assertNotContains(page, listed("suivi.maroua"))

    def test_the_cooperative_administrator_sees_only_its_own_people(self):
        self.login("coop.esp")

        page = self.client.get(ACCESS_PAGE)

        self.assertContains(page, listed("membre.esp"))
        for username in ("agent.a", "suivi.maroua", "coop.lum"):
            self.assertNotContains(page, listed(username))
        self.assertNotContains(page, "/desactiver/")

    def test_the_super_administrator_disables_then_enables_an_account(self):
        target = account("agent.b")
        open_session = Client()
        open_session.force_login(target)
        self.login("admin")

        response = self.client.post(f"/acces/compte/{target.pk}/desactiver/")

        self.assertRedirects(response, ACCESS_PAGE, fetch_redirect_response=False)
        self.assertFalse(account("agent.b").is_active)
        self.assertEqual(open_session.get("/").status_code, 302)
        page = self.client.get(ACCESS_PAGE)
        self.assertContains(page, "désactivé")
        self.assertContains(page, f'action="/acces/compte/{target.pk}/reactiver/"')
        self.client.post(f"/acces/compte/{target.pk}/reactiver/")
        self.assertTrue(account("agent.b").is_active)

    def test_after_an_action_the_search_stays(self):
        target = account("agent.b")
        self.login("admin")

        page = self.client.get(ACCESS_PAGE, {"q": "agent"})
        response = self.client.post(f"/acces/compte/{target.pk}/desactiver/", {"q": "agent"})

        self.assertContains(page, '<input type="hidden" name="q" value="agent">')
        self.assertRedirects(response, f"{ACCESS_PAGE}?q=agent", fetch_redirect_response=False)
        member = account("membre.esp")
        response = self.client.post(f"/acces/{member.pk}/retirer/", {"q": "Espoir"})
        self.assertRedirects(response, f"{ACCESS_PAGE}?q=Espoir", fetch_redirect_response=False)

    def test_only_the_super_administrator_disables_accounts(self):
        target = account("membre.esp")
        for username in ("coop.esp", "suivi.maroua", "agence.fao"):
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.post(f"/acces/compte/{target.pk}/desactiver/").status_code, 403)
        self.login("admin")
        self.assertEqual(self.client.post(f"/acces/compte/{account('admin').pk}/desactiver/").status_code, 404)
        self.assertEqual(self.client.get(f"/acces/compte/{target.pk}/desactiver/").status_code, 405)
        self.assertEqual(self.client.post(f"/acces/compte/{target.pk}/effacer/").status_code, 404)
        self.assertTrue(account("membre.esp").is_active)
        self.assertTrue(account("admin").is_active)
