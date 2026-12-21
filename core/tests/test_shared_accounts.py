"""Sur le site de test, un compte de démonstration sert à toute une salle de formation : son mot de passe ne se
change pas. Un participant ne peut donc pas bloquer l'accès des autres. Les comptes personnels, eux, le changent."""
from django.test import TestCase, override_settings

from core import permissions as perms
from core.accounts import all_demo_usernames, is_shared_test_account
from core.models import AuditEntry
from kobo.tests.test_kobo import make_user

OLD, NEW = "x", "Un-nouveau-mot-de-passe-2027"
CHANGE = {"old_password": OLD, "new_password1": NEW, "new_password2": NEW}
FORM = 'name="new_password1"'
MENU_LINK = 'href="/mot-de-passe/"'


@override_settings(DEMO_MODE=True)
class SharedAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.shared = make_user("suivi.maroua", perms.SUIVI)  # un compte de démonstration
        cls.personal = make_user("personne.essai", perms.SUIVI)  # un compte créé pendant la formation

    def test_every_demonstration_account_is_shared_on_the_test_site(self):
        for username in all_demo_usernames():
            with self.subTest(username=username):
                self.assertTrue(is_shared_test_account(type("Compte", (), {"username": username})()))
        self.assertFalse(is_shared_test_account(self.personal))

    def test_the_page_says_why_the_password_of_a_shared_account_does_not_change(self):
        self.client.force_login(self.shared)

        page = self.client.get("/mot-de-passe/")

        self.assertContains(page, "sert à toute la salle", status_code=403)
        self.assertNotContains(page, FORM, status_code=403)

    def test_a_shared_account_keeps_its_password_even_when_the_form_is_sent(self):
        self.client.force_login(self.shared)

        self.client.post("/mot-de-passe/", CHANGE)

        self.shared.refresh_from_db()
        self.assertTrue(self.shared.check_password(OLD))
        self.assertFalse(AuditEntry.objects.filter(action=AuditEntry.PASSWORD_CHANGED).exists())

    def test_what_a_participant_types_stays_out_of_error_reports(self):
        self.client.force_login(self.shared)

        response = self.client.post("/mot-de-passe/", CHANGE)

        self.assertEqual(getattr(response.wsgi_request, "sensitive_post_parameters", None), "__ALL__")

    def test_the_menu_of_a_shared_account_has_no_password_link(self):
        self.client.force_login(self.shared)

        self.assertNotContains(self.client.get("/"), MENU_LINK)

    def test_a_personal_account_on_the_test_site_changes_its_password(self):
        self.client.force_login(self.personal)

        self.assertContains(self.client.get("/"), MENU_LINK)
        self.assertContains(self.client.get("/mot-de-passe/"), FORM)
        self.client.post("/mot-de-passe/", CHANGE)

        self.personal.refresh_from_db()
        self.assertTrue(self.personal.check_password(NEW))

    @override_settings(DEMO_MODE=False)
    def test_on_a_production_site_every_account_changes_its_password(self):
        self.client.force_login(self.shared)

        self.assertContains(self.client.get("/mot-de-passe/"), FORM)
        self.client.post("/mot-de-passe/", CHANGE)

        self.shared.refresh_from_db()
        self.assertTrue(self.shared.check_password(NEW))
