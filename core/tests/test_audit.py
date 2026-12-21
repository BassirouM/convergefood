"""Journal des accès (qui a fait quoi sur les comptes et les accès, et quand) et durée de session par profil."""
import re
import shutil
import smtplib
import tempfile
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.base import BaseEmailBackend
from django.test import Client, TestCase, override_settings

from core import codes
from core import permissions as perms
from core.demo import run_demo_setup
from core.models import AuditEntry
from plans.models import Cooperative, Partner

MEDIA = tempfile.mkdtemp(prefix="cf-journal-media-")
JOURNAL = "/acces/journal/"
STRONG = "Arachide-Grillee-2027"
SHOWN_CODE = re.compile(r'class="code-value"[^>]*>(\d{3})\s(\d{3})<')


class RefusingMailServer(BaseEmailBackend):
    """Serveur de courriel qui refuse tout envoi."""

    def send_messages(self, email_messages):
        raise smtplib.SMTPException("serveur de courriel hors service")


def account(username):
    return get_user_model().objects.select_related("profile").get(username=username)


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, PUBLIC_MODE=False, KOBO_MODE="mock",
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AuditTestCase(TestCase):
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
        AuditEntry.objects.all().delete()

    def login(self, username):
        self.client.force_login(account(username))

    def only_entry(self):
        self.assertEqual(AuditEntry.objects.count(), 1, list(AuditEntry.objects.values_list("action", flat=True)))
        return AuditEntry.objects.get()


class RecordedActionsTests(AuditTestCase):
    def test_an_access_decision_keeps_who_whom_and_where(self):
        cases = (("accepter", "acces_donne"), ("refuser", "acces_refuse"))
        for path, action in cases:
            with self.subTest(action=action):
                AuditEntry.objects.all().delete()
                target = account("demande.esp")
                target.access_request.status = "attente"
                target.access_request.save()
                self.login("coop.esp")

                self.client.post(f"/acces/{target.pk}/{path}/")

                entry = self.only_entry()
                self.assertEqual((entry.action, entry.actor, entry.target, entry.cooperative),
                                 (action, account("coop.esp"), target, self.esp))
                self.assertEqual((entry.actor_name, entry.target_name), ("coop.esp", "demande.esp"))

    def test_a_withdrawn_access_is_recorded(self):
        self.login("coop.esp")

        self.client.post(f"/acces/{account('membre.esp').pk}/retirer/")

        self.assertEqual(self.only_entry().action, "acces_retire")

    def test_a_created_account_is_recorded_with_its_profile_but_not_its_code(self):
        self.login("admin")

        response = self.client.post("/acces/ajouter/", {"role": perms.AGENT, "username": "6 77 00 11 55",
                                                        "display_name": "Agent C", "partner": Partner.objects.get(code="B").pk})

        code = "".join(SHOWN_CODE.search(response.content.decode()).groups())
        created = self.only_entry()
        self.assertEqual((created.action, created.actor_name, created.target_name),
                         ("compte_cree", "admin", "+237677001155"))
        self.assertIn("Agent de terrain", created.detail)
        self.assertNotIn(code, created.detail)

    def test_disabling_and_enabling_are_recorded(self):
        target = account("agent.b")
        self.login("admin")

        self.client.post(f"/acces/compte/{target.pk}/desactiver/")
        self.client.post(f"/acces/compte/{target.pk}/reactiver/")

        self.assertEqual(list(AuditEntry.objects.order_by("pk").values_list("action", flat=True)),
                         ["compte_desactive", "compte_reactive"])

    def test_a_given_code_then_its_use_are_recorded(self):
        member = account("membre.esp")
        self.login("coop.esp")

        response = self.client.post(f"/acces/code/{member.pk}/")
        code = "".join(SHOWN_CODE.search(response.content.decode()).groups())
        self.client.logout()
        self.client.post("/code/", {"username": "membre.esp", "code": code, "password1": STRONG, "password2": STRONG})

        given, used = AuditEntry.objects.order_by("pk")
        self.assertEqual((given.action, given.actor_name, given.target_name), ("code_donne", "coop.esp", "membre.esp"))
        self.assertEqual((used.action, used.actor_name, used.target_name), ("code_utilise", "membre.esp", "membre.esp"))
        self.assertEqual(used.cooperative, self.esp)
        self.assertNotIn(code, given.detail + used.detail)

    def test_a_mailed_code_is_recorded_only_when_a_mail_leaves(self):
        get_user_model().objects.filter(username="agent.a").update(email="")
        for username in ("inconnu", "agent.a"):
            self.client.post("/code/par-courriel/", {"username": username})
        self.assertEqual(AuditEntry.objects.count(), 0)

        self.client.post("/code/par-courriel/", {"username": "membre.esp"})

        entry = self.only_entry()
        self.assertEqual((entry.action, entry.actor, entry.target_name), ("code_courriel", None, "membre.esp"))
        self.assertEqual(len(mail.outbox), 1)

    def test_a_password_change_is_recorded(self):
        self.client.login(username="membre.esp", password=settings.DEMO_PASSWORD)
        AuditEntry.objects.all().delete()

        with self.settings(DEMO_MODE=False):  # sur le site de test, un compte de démonstration garde son mot de passe
            self.client.post("/mot-de-passe/", {"old_password": settings.DEMO_PASSWORD, "new_password1": STRONG,
                                                "new_password2": STRONG})

        entry = self.only_entry()
        self.assertEqual((entry.action, entry.actor_name, entry.target_name), ("mot_de_passe_change", "membre.esp",
                                                                              "membre.esp"))

    def test_an_access_request_is_recorded(self):
        self.client.post("/demander-un-acces/", {
            "cooperative": self.esp.pk, "display_name": "Trésorerie", "username": "6 77 00 11 66",
            "password1": STRONG, "password2": STRONG, "site_web": "",
        })

        entry = self.only_entry()
        self.assertEqual((entry.action, entry.actor_name, entry.cooperative), ("demande_acces", "+237677001166",
                                                                              self.esp))

    def test_a_code_whose_mail_did_not_leave_is_not_recorded(self):
        with override_settings(EMAIL_BACKEND="core.tests.test_audit.RefusingMailServer"), \
                self.assertLogs("core.codes", level="ERROR"):
            self.client.post("/code/par-courriel/", {"username": "membre.esp"})

        self.assertEqual(AuditEntry.objects.count(), 0)

    def test_resetting_the_demo_empties_the_journal(self):
        self.login("admin")
        self.client.post(f"/acces/compte/{account('agent.b').pk}/desactiver/")

        run_demo_setup(reset=True)

        self.assertFalse(AuditEntry.objects.filter(action=AuditEntry.ACCOUNT_DISABLED).exists())

    def test_names_stay_when_the_account_is_deleted(self):
        target = account("agent.b")
        self.login("admin")
        self.client.post(f"/acces/compte/{target.pk}/desactiver/")

        target.delete()

        entry = self.only_entry()
        self.assertEqual((entry.target, entry.target_name), (None, "agent.b"))


class JournalPageTests(AuditTestCase):
    def test_the_super_administrator_reads_every_entry(self):
        self.login("coop.esp")
        self.client.post(f"/acces/{account('membre.esp').pk}/retirer/")
        self.login("admin")
        self.client.post(f"/acces/compte/{account('agent.b').pk}/desactiver/")

        page = self.client.get(JOURNAL)

        self.assertContains(page, "a retiré l&#x27;accès à")
        self.assertContains(page, "a désactivé le compte")
        self.assertContains(self.client.get("/acces/"), f'href="{JOURNAL}"')

    def test_the_cooperative_administrator_reads_only_its_cooperative(self):
        self.login("admin")
        UserProfile = account("coop.lum").profile.__class__
        lum_member = get_user_model().objects.create_user("membre.lum")
        UserProfile.objects.create(user=lum_member, role=perms.MEMBRE, cooperative=self.lum, display_name="Membre LUM")
        self.client.post(f"/acces/{lum_member.pk}/retirer/")
        self.login("coop.esp")
        self.client.post(f"/acces/{account('membre.esp').pk}/retirer/")

        page = self.client.get(JOURNAL)

        self.assertContains(page, "membre.esp")
        self.assertNotContains(page, "membre.lum")
        self.assertContains(self.client.get("/acces/"), f'href="{JOURNAL}"')

    def test_who_reads_the_journal(self):
        cases = (("admin", 200), ("coop.esp", 200), ("suivi.maroua", 403), ("agence.fao", 403), ("agent.a", 403),
                 ("membre.esp", 403))
        for username, status in cases:
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.get(JOURNAL).status_code, status)

    def test_the_demo_journal_tells_the_story_of_the_members(self):
        run_demo_setup(reset=True)
        self.login("coop.esp")

        page = self.client.get(JOURNAL)

        self.assertContains(page, "a donné l&#x27;accès à")
        self.assertContains(page, "a demandé l&#x27;accès")


class SessionLengthTests(AuditTestCase):
    def test_phones_in_the_field_stay_signed_in_a_month(self):
        for username in ("coop.esp", "membre.esp", "agent.a"):
            with self.subTest(username=username):
                client = Client()
                client.force_login(account(username))

                self.assertEqual(client.session.get_expiry_age(), 30 * 24 * 3600)

    def test_office_accounts_sign_in_again_after_eight_hours(self):
        for username in ("admin", "suivi.maroua", "agence.fao"):
            with self.subTest(username=username):
                client = Client()
                client.force_login(account(username))

                self.assertEqual(client.session.get_expiry_age(), 8 * 3600)

    def test_a_disabled_field_account_loses_its_long_session(self):
        client = Client()
        client.force_login(account("membre.esp"))
        self.login("admin")

        self.client.post(f"/acces/compte/{account('membre.esp').pk}/desactiver/")

        self.assertEqual(client.get("/ma-cooperative/").status_code, 302)
