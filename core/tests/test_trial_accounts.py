"""`python manage.py creer_comptes_essai` : des comptes de la coordination pour découvrir le site de test.

Le mot de passe est tiré au hasard sur le serveur et écrit dans un fichier que seul le titulaire du site lit :
la commande ne l'affiche jamais. Sur le site de production, rien n'est créé."""
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth import authenticate, get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from core.demo import reset_demo_data
from core.models import UserProfile

User = get_user_model()
TITLE = "Coordination (compte d'essai)"


@override_settings(DEMO_MODE=True)
class TrialAccountsTests(TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="cf-essai-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.file = self.folder / "comptes-essai.txt"

    def run_command(self, *names):
        out = StringIO()
        call_command("creer_comptes_essai", *names, fichier=str(self.file), stdout=out)
        return out.getvalue()

    def passwords(self):
        """Lit le fichier écrit par la commande : {identifiant: mot de passe}."""
        found = {}
        for line in self.file.read_text(encoding="utf-8").splitlines():
            if line.startswith("Identifiant : "):
                name, _, secret = line.removeprefix("Identifiant : ").partition("    Mot de passe : ")
                found[name.strip()] = secret.strip()
        return found

    def test_each_account_is_a_coordination_account_that_signs_in_with_the_password_of_the_file(self):
        self.run_command("coordination.essai1", "coordination.essai2")
        passwords = self.passwords()
        self.assertEqual(set(passwords), {"coordination.essai1", "coordination.essai2"})
        self.assertNotEqual(passwords["coordination.essai1"], passwords["coordination.essai2"])
        for name, secret in passwords.items():
            profile = UserProfile.objects.get(user__username=name)
            self.assertEqual(profile.role, "suivi")
            self.assertEqual(profile.organization, "PAM")
            self.assertEqual(profile.display_name, TITLE)
            self.assertIsNotNone(authenticate(username=name, password=secret))
            self.assertGreaterEqual(len(secret), 12)

    def test_a_trial_account_opens_the_dashboard(self):
        self.run_command("coordination.essai1")
        secret = self.passwords()["coordination.essai1"]
        self.assertTrue(self.client.login(username="coordination.essai1", password=secret))
        self.assertEqual(self.client.get("/tableau-de-bord/").status_code, 200)

    def test_the_password_is_never_shown_on_screen(self):
        output = self.run_command("coordination.essai1")
        secret = self.passwords()["coordination.essai1"]
        self.assertNotIn(secret, output)
        self.assertIn("coordination.essai1", output)
        self.assertIn(str(self.file), output)

    def test_running_again_gives_a_new_password_to_the_same_account(self):
        self.run_command("coordination.essai1")
        first = self.passwords()["coordination.essai1"]
        output = self.run_command("coordination.essai1")
        second = self.passwords()["coordination.essai1"]
        self.assertNotEqual(first, second)
        self.assertEqual(User.objects.filter(username="coordination.essai1").count(), 1)
        self.assertIsNone(authenticate(username="coordination.essai1", password=first))
        self.assertIsNotNone(authenticate(username="coordination.essai1", password=second))
        self.assertIn("nouveau mot de passe", output)

    def test_a_trial_account_stays_when_the_test_data_are_reset(self):
        self.run_command("coordination.essai1")
        reset_demo_data()
        self.assertTrue(User.objects.filter(username="coordination.essai1").exists())

    def test_a_demonstration_account_is_refused(self):
        for name in ("admin", "suivi.maroua", "coop.esp"):
            with self.subTest(name=name), self.assertRaisesMessage(CommandError, name):
                self.run_command(name)
        self.assertFalse(self.file.exists())

    def test_an_account_with_another_profile_is_left_as_it_is(self):
        user = User.objects.create_user(username="lecteur.fao", password=None)
        UserProfile.objects.create(user=user, role="lecteur", organization="FAO")
        with self.assertRaisesMessage(CommandError, "lecteur.fao"):
            self.run_command("lecteur.fao")
        self.assertEqual(UserProfile.objects.get(user=user).role, "lecteur")
        self.assertFalse(user.has_usable_password())

    def test_an_identifier_with_spaces_capitals_or_accents_is_refused(self):
        for name in ("Coordination essai", "coordination.é", "COORD"):
            with self.subTest(name=name), self.assertRaises(CommandError):
                self.run_command(name)
        self.assertEqual(UserProfile.objects.filter(role="suivi").count(), 0)

    def test_nothing_is_created_when_one_identifier_is_refused(self):
        with self.assertRaises(CommandError):
            self.run_command("coordination.essai1", "admin")
        self.assertFalse(User.objects.filter(username="coordination.essai1").exists())
        self.assertFalse(self.file.exists())


@override_settings(DEMO_MODE=False)
class ProductionSiteTests(TestCase):
    def test_nothing_is_created_on_the_production_site(self):
        folder = Path(tempfile.mkdtemp(prefix="cf-essai-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        target = folder / "comptes-essai.txt"
        with self.assertRaisesMessage(CommandError, "site de test"):
            call_command("creer_comptes_essai", "coordination.essai1", fichier=str(target), stdout=StringIO())
        self.assertFalse(User.objects.filter(username="coordination.essai1").exists())
        self.assertFalse(target.exists())
