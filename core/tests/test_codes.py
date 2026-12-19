"""Codes à usage unique, pour un premier accès ou un mot de passe oublié.

Un code a six chiffres. Il est donné par l'administrateur de la coopérative (à ses membres), par le super
administrateur (à tout compte), ou envoyé par courriel au compte qui le demande. Il ne sert qu'une fois.
"""
import re
import shutil
import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from core import codes
from core import permissions as perms
from core.forms import MAX_FAILURES as LOGIN_FAILURES
from core.demo import run_demo_setup
from core.models import OneTimeCode, UserProfile
from plans.models import Cooperative

MEDIA = tempfile.mkdtemp(prefix="cf-codes-media-")
NEW_PASSWORD = "Sorgho-Rouge-2027"
WRONG_CODE = "Ce code ne correspond pas à cet identifiant"
SENT = "Si ce compte a une adresse électronique"
TOO_MANY = "Réessayez dans une heure"
SHOWN_CODE = re.compile(r'class="code-value"[^>]*>(\d{3})\s(\d{3})<')
MAILED_CODE = re.compile(r"\b(\d{3}) (\d{3})\b")
CODE_PAGE = "/code/"
MAIL_PAGE = "/code/par-courriel/"
TUNNEL = {"HTTP_HOST": "plain-words.trycloudflare.com", "HTTP_CF_CONNECTING_IP": "203.0.113.7",
          "HTTP_X_FORWARDED_FOR": "203.0.113.7", "HTTP_X_FORWARDED_PROTO": "https"}


def account(username):
    return get_user_model().objects.select_related("profile").get(username=username)


def other(code: str) -> str:
    """Un code de six chiffres différent de `code`."""
    return f"{(int(code) + 1) % 1_000_000:06d}"


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, PUBLIC_MODE=False, KOBO_MODE="mock")
class CodeTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()

    def use(self, username, code, password=NEW_PASSWORD, second=None, **extra):
        data = {"username": username, "code": code, "password1": password,
                "password2": password if second is None else second}
        return self.client.post(CODE_PAGE, data, **extra)

    def ask_by_mail(self, username):
        return self.client.post(MAIL_PAGE, {"username": username})


class IssueTests(CodeTestCase):
    def test_a_code_has_six_digits_and_only_its_fingerprint_is_kept(self):
        member = account("membre.esp")

        code = codes.issue(member)

        self.assertRegex(code, r"^\d{6}$")
        self.assertNotIn(code, OneTimeCode.objects.get(user=member).digest)

    def test_a_new_code_cancels_the_previous_one(self):
        member = account("membre.esp")
        first = codes.issue(member)
        second = codes.issue(member)
        while second == first:
            second = codes.issue(member)

        self.assertContains(self.use("membre.esp", first), WRONG_CODE)
        self.assertEqual(self.use("membre.esp", second).status_code, 302)


    def test_a_new_code_starts_with_all_its_tries(self):
        member = account("membre.esp")
        first = codes.issue(member)
        for _ in range(codes.MAX_FAILURES - 1):
            self.use("membre.esp", other(first))

        second = codes.issue(member)
        self.use("membre.esp", other(second))

        self.assertEqual(self.use("membre.esp", second).status_code, 302)


    def test_a_fingerprint_copied_to_another_account_opens_nothing(self):
        member, other_account = account("membre.esp"), account("demande.esp")
        code = codes.issue(member)
        codes.issue(other_account)
        OneTimeCode.objects.filter(user=other_account).update(digest=OneTimeCode.objects.get(user=member).digest)

        self.assertContains(self.use("demande.esp", code), WRONG_CODE)


class UseCodeTests(CodeTestCase):
    def test_the_right_code_sets_the_password_and_opens_the_session(self):
        member = account("membre.esp")
        code = codes.issue(member)

        response = self.use("MEMBRE.ESP", code)

        self.assertRedirects(response, "/", fetch_redirect_response=False)
        member.refresh_from_db()
        self.assertTrue(member.check_password(NEW_PASSWORD))
        self.assertEqual(int(self.client.session["_auth_user_id"]), member.pk)
        self.assertFalse(OneTimeCode.objects.filter(user=member).exists())
        self.assertIn("Mot de passe enregistré", " ".join(str(m) for m in get_messages(response.wsgi_request)))

    def test_spaces_in_the_typed_code_are_ignored(self):
        code = codes.issue(account("membre.esp"))

        self.assertEqual(self.use("membre.esp", f"{code[:3]} {code[3:]}").status_code, 302)

    def test_a_wrong_code_is_refused_and_five_mistakes_cancel_the_code(self):
        member = account("membre.esp")
        code = codes.issue(member)

        for _ in range(codes.MAX_FAILURES):
            self.assertContains(self.use("membre.esp", other(code)), WRONG_CODE)

        self.assertContains(self.use("membre.esp", code), WRONG_CODE)
        self.assertFalse(OneTimeCode.objects.filter(user=member).exists())
        self.assertFalse(account("membre.esp").check_password(NEW_PASSWORD))

    def test_something_that_is_not_six_digits_does_not_use_up_a_try(self):
        member = account("membre.esp")
        code = codes.issue(member)

        for _ in range(codes.MAX_FAILURES):
            self.assertContains(self.use("membre.esp", "12a45"), WRONG_CODE)

        self.assertEqual(self.use("membre.esp", code).status_code, 302)

    def test_a_locked_identifier_opens_again_with_the_new_password(self):
        for _ in range(LOGIN_FAILURES):
            self.client.post("/connexion/", {"username": "membre.esp", "password": "faux"})
        code = codes.issue(account("membre.esp"))
        self.assertEqual(self.use("membre.esp", code).status_code, 302)
        self.client.logout()

        response = self.client.post("/connexion/", {"username": "membre.esp", "password": NEW_PASSWORD})

        self.assertEqual(response.status_code, 302)

    def test_an_unknown_identifier_gets_the_same_answer_as_a_wrong_code(self):
        self.assertContains(self.use("personne.inconnue", "123456"), WRONG_CODE)

    def test_an_expired_code_is_refused(self):
        member = account("membre.esp")
        code = codes.issue(member)
        OneTimeCode.objects.filter(user=member).update(expires_at=timezone.now() - timedelta(seconds=1))

        self.assertContains(self.use("membre.esp", code), WRONG_CODE)

    def test_a_code_works_only_once(self):
        code = codes.issue(account("membre.esp"))
        self.assertEqual(self.use("membre.esp", code).status_code, 302)
        self.client.logout()

        self.assertContains(self.use("membre.esp", code, password="Mil-Penicillaire-2027"), WRONG_CODE)

    def test_a_disabled_account_cannot_use_a_code(self):
        member = account("membre.esp")
        code = codes.issue(member)
        member.is_active = False
        member.save()

        self.assertContains(self.use("membre.esp", code), WRONG_CODE)

    def test_a_weak_password_is_refused_and_the_code_still_works(self):
        code = codes.issue(account("membre.esp"))

        response = self.use("membre.esp", code, password="12345678")

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, WRONG_CODE)
        self.assertTrue(response.context["form"].has_error("password1"))
        self.assertEqual(self.use("membre.esp", code).status_code, 302)

    def test_two_different_passwords_are_refused(self):
        code = codes.issue(account("membre.esp"))

        response = self.use("membre.esp", code, second="Autre-Chose-2027")

        self.assertContains(response, "Les deux mots de passe sont différents.")
        self.assertFalse(account("membre.esp").check_password(NEW_PASSWORD))

    def test_an_empty_code_is_explained(self):
        response = self.use("membre.esp", "")

        self.assertContains(response, "Tapez le code reçu")

    def test_the_page_is_public_and_linked_from_the_login_page(self):
        self.assertContains(self.client.get("/connexion/"), f'href="{CODE_PAGE}"')
        page = self.client.get(CODE_PAGE)
        self.assertContains(page, "<h1")
        self.assertContains(page, f'href="{MAIL_PAGE}"')
        self.assertContains(page, 'autocomplete="one-time-code"')
        self.assertContains(page, 'inputmode="numeric"')

    def test_an_open_session_goes_home(self):
        self.client.force_login(account("membre.esp"))

        self.assertRedirects(self.client.get(CODE_PAGE), "/", fetch_redirect_response=False)

    def test_too_many_mistakes_from_one_device_are_stopped(self):
        for number in range(codes.DEVICE_LIMIT):
            self.use(f"inconnu{number}", "000000")

        response = self.use("membre.esp", codes.issue(account("membre.esp")))

        self.assertContains(response, TOO_MANY, status_code=429)
        self.assertFalse(account("membre.esp").check_password(NEW_PASSWORD))

    @override_settings(PUBLIC_MODE=True, ALLOWED_HOSTS=["127.0.0.1", "testserver", ".trycloudflare.com"])
    def test_administrator_accounts_cannot_use_a_code_through_the_public_link(self):
        code = codes.issue(account("admin"))

        response = self.use("admin", code, **TUNNEL)

        self.assertContains(response, "ne s&#x27;ouvrent pas par le lien public")
        self.assertFalse(account("admin").check_password(NEW_PASSWORD))
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(PUBLIC_MODE=True, ALLOWED_HOSTS=["127.0.0.1", "testserver", ".trycloudflare.com"])
    def test_other_accounts_use_a_code_through_the_public_link(self):
        code = codes.issue(account("membre.esp"))

        self.assertEqual(self.use("membre.esp", code, **TUNNEL).status_code, 302)


class MailedCodeTests(CodeTestCase):
    def test_an_account_with_an_address_receives_a_code_that_works(self):
        member = account("membre.esp")

        response = self.ask_by_mail("membre.esp")

        self.assertContains(response, SENT)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [member.email])
        code = "".join(MAILED_CODE.search(mail.outbox[0].body).groups())
        self.assertIn(CODE_PAGE, mail.outbox[0].body)
        self.assertEqual(self.use("membre.esp", code).status_code, 302)

    def test_the_answer_does_not_tell_whether_the_account_exists(self):
        for username in ("membre.esp", "personne.inconnue"):
            self.assertContains(self.ask_by_mail(username), SENT)

        self.assertEqual(len(mail.outbox), 1)

    def test_an_account_without_address_gets_no_mail(self):
        get_user_model().objects.filter(username="membre.esp").update(email="")

        self.assertContains(self.ask_by_mail("membre.esp"), SENT)
        self.assertEqual(mail.outbox, [])
        self.assertFalse(OneTimeCode.objects.exists())

    def test_a_mailed_code_lasts_one_hour(self):
        self.ask_by_mail("membre.esp")

        row = OneTimeCode.objects.get(user=account("membre.esp"))
        self.assertAlmostEqual((row.expires_at - row.created_at).total_seconds(), 3600, delta=1)
        self.assertIsNone(row.created_by)

    def test_one_account_gets_three_mails_per_hour_at_most(self):
        for _ in range(codes.MAILS_PER_ACCOUNT + 1):
            self.assertContains(self.ask_by_mail("membre.esp"), SENT)

        self.assertEqual(len(mail.outbox), codes.MAILS_PER_ACCOUNT)

    def test_too_many_requests_from_one_device_are_stopped(self):
        for number in range(codes.MAIL_DEVICE_LIMIT):
            self.ask_by_mail(f"inconnu{number}")

        response = self.ask_by_mail("membre.esp")

        self.assertContains(response, TOO_MANY, status_code=429)
        self.assertEqual(mail.outbox, [])

    def test_an_empty_identifier_is_explained(self):
        self.assertContains(self.ask_by_mail(""), "Écrivez votre identifiant.")
        self.assertEqual(mail.outbox, [])


class GiveCodeTests(CodeTestCase):
    def give(self, giver, username):
        self.client.force_login(account(giver))
        return self.client.post(f"/acces/code/{account(username).pk}/")

    def shown_code(self, response) -> str:
        return "".join(SHOWN_CODE.search(response.content.decode()).groups())

    def test_a_cooperative_administrator_gives_a_code_to_a_member(self):
        response = self.give("coop.esp", "membre.esp")

        self.assertContains(response, "membre.esp")
        code = self.shown_code(response)
        self.assertEqual(OneTimeCode.objects.get(user=account("membre.esp")).created_by, account("coop.esp"))
        self.client.logout()
        self.assertEqual(self.use("membre.esp", code).status_code, 302)

    def test_the_page_with_the_code_is_never_kept(self):
        response = self.give("coop.esp", "membre.esp")

        self.assertIn("no-store", response["Cache-Control"])

    def test_a_given_code_lasts_seven_days(self):
        response = self.give("coop.esp", "membre.esp")

        row = OneTimeCode.objects.get(user=account("membre.esp"))
        self.assertAlmostEqual((row.expires_at - row.created_at).total_seconds(), 7 * 24 * 3600, delta=1)
        # Une durée plutôt qu'une date : en démonstration, la date simulée ne doit pas contredire l'horloge réelle.
        self.assertContains(response, "Valable 7 jours, pour une seule fois.")
        self.assertNotContains(response, "Valable jusqu'au")

    def test_who_gives_a_code_to_whom(self):
        outsider = get_user_model().objects.create_user("membre.autre", password="x")
        UserProfile.objects.create(user=outsider, role=perms.MEMBRE,
                                   cooperative=Cooperative.objects.exclude(code="ESP").first())
        cases = [
            ("coop.esp", "demande.esp", 404), ("coop.esp", "membre.autre", 404), ("coop.esp", "agent.a", 404),
            ("coop.esp", "coop.esp", 404), ("coop.esp", "coop.lum", 404), ("admin", "admin", 404),
            ("agence.fao", "membre.esp", 403), ("suivi.maroua", "membre.esp", 403), ("membre.esp", "membre.esp", 403),
            ("admin", "agent.a", 200), ("admin", "coop.esp", 200), ("admin", "membre.esp", 200),
        ]
        for giver, username, status in cases:
            with self.subTest(giver=giver, account=username):
                OneTimeCode.objects.all().delete()

                self.assertEqual(self.give(giver, username).status_code, status)
                self.assertEqual(OneTimeCode.objects.filter(user=account(username)).exists(), status == 200)

    def test_a_disabled_account_gets_no_code(self):
        get_user_model().objects.filter(username="agent.a").update(is_active=False)

        self.assertEqual(self.give("admin", "agent.a").status_code, 404)
        self.assertFalse(perms.can_give_code(account("admin"), account("agent.a")))

    def test_giving_a_code_needs_a_post(self):
        self.client.force_login(account("coop.esp"))

        self.assertEqual(self.client.get(f"/acces/code/{account('membre.esp').pk}/").status_code, 405)

    def test_the_access_page_offers_a_code_for_members_only(self):
        self.client.force_login(account("coop.esp"))

        page = self.client.get("/acces/")

        self.assertContains(page, "Donner un code")
        self.assertContains(page, f'action="/acces/code/{account("membre.esp").pk}/"')
        self.assertNotContains(page, f'action="/acces/code/{account("demande.esp").pk}/"')
        self.assertNotContains(page, f'action="/acces/code/{account("coop.esp").pk}/"')

    def test_the_super_administrator_sees_the_code_button_for_cooperative_administrators(self):
        self.client.force_login(account("admin"))

        page = self.client.get("/acces/")

        self.assertContains(page, f'action="/acces/code/{account("coop.esp").pk}/"')
        self.assertNotContains(page, f'action="/acces/code/{account("demande.esp").pk}/"')
