"""Démonstration complète, 21 comptes de test, chiffres attendus, scénario Kobo du jury, reconstruction."""
import shutil
import tempfile
from datetime import date
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils.crypto import get_random_string

from core.demo import collect_demo_checks, create_demo_accounts, load_expected, run_demo_setup
from kobo.models import MockSubmission
from kobo.registry import get_form
from kobo.simulation import create_mock_submission
from kobo.sync import run_sync
from plans.models import Commitment, Cooperative, FollowUp
from plans.services import cooperative_progress, dashboard_data

MEDIA = tempfile.mkdtemp(prefix="cf-demo-tests-")
HOSTED_PASSWORD = get_random_string(20)  # propre à chaque passage : aucun mot de passe n'est écrit dans les tests


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class DemoSetupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.summary = run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_every_expected_figure_is_found(self):
        gaps = [check.line() for check in collect_demo_checks(simulate=False) if not check.ok]
        self.assertEqual(gaps, [])

    def test_21_accounts_with_roles_and_scopes(self):
        accounts = {account.username: account for account in create_demo_accounts()}
        self.assertEqual(len(accounts), 21)
        self.assertEqual(list(accounts), load_expected()["comptes_de_test"]["identifiants"])
        self.assertEqual(accounts["suivi.maroua"].name, "Sous-bureau de Maroua (démo)")
        self.assertEqual(accounts["agent.b"].role, "agent")
        self.assertTrue(accounts["agent.a"].scope.startswith("9 coopératives du partenaire A"))
        self.assertEqual(accounts["coop.esp"].scope, "Coopérative Espoir (Yagoua)")
        self.assertEqual(accounts["coop.esp"].name, "Coopérative Espoir (démo)")
        admin = get_user_model().objects.get(username="admin")
        self.assertTrue(admin.is_superuser and admin.is_staff)
        self.assertFalse(get_user_model().objects.get(username="suivi.maroua").is_staff)
        self.assertTrue(get_user_model().objects.get(username="lecteur").email.endswith("@example.org"))

    def test_login_with_demo_password(self):
        self.assertTrue(self.client.login(username="coop.esp", password=settings.DEMO_PASSWORD))
        self.assertFalse(self.client.login(username="coop.esp", password="mauvais"))

    def test_jury_scenario_after_kobo_simulation(self):
        create_mock_submission(get_user_model().objects.get(username="agent.b"), {
            "engagement": Commitment.objects.get(code="ESP-04"), "date_visite": date(2027, 4, 19),
            "etat": "realise", "valeur_atteinte": None, "commentaire": "Compte rendu affiché.",
        })
        self.assertEqual(run_sync().created, 1)
        data = dashboard_data(Cooperative.objects.all())
        self.assertEqual((data.by_category["realise"], data.progress_pct), (55, 43))
        self.assertEqual((len(data.late_rows), data.late_coops), (5, 4))
        self.assertEqual(cooperative_progress(Cooperative.objects.get(code="ESP")), (4, 8, 50))

    def test_full_check_list_including_simulation_is_ok_and_rolled_back(self):
        checks = collect_demo_checks()
        self.assertEqual([check.line() for check in checks if not check.ok], [])
        self.assertTrue(any("simulation Kobo" in check.name for check in checks))
        self.assertEqual(FollowUp.objects.count(), 297)
        self.assertFalse(MockSubmission.objects.filter(kobo_id=41730298).exists())

    def test_validation_story(self):
        approved = FollowUp.objects.filter(validation_status="approved")
        pending = FollowUp.objects.filter(validation_status="")
        self.assertGreater(approved.count(), 200)
        self.assertGreater(pending.count(), 0)
        self.assertFalse(pending.filter(visit_date__lte=date(2027, 4, 12)).exists())
        self.assertEqual(set(approved.values_list("validated_by", flat=True)), {"suivi.maroua"})
        self.assertFalse(FollowUp.objects.filter(validation_status="not_approved").exists())

    def test_espoir_photo_is_copied(self):
        last = FollowUp.objects.get(kobo_id=41730288)
        self.assertTrue(last.photo.name.startswith("preuves/41730288_bon_livraison"))

    def test_rebuild_from_kobo_gives_the_same_platform(self):
        validated = FollowUp.objects.filter(validation_status="approved").count()
        out = StringIO()
        call_command("sync_kobo", "--reconstruire", stdout=out)
        self.assertRegex(out.getvalue(), r"Copie locale effacée : \d+ enregistrements")
        self.assertIn("297 reçues, 297 nouvelles, 0 modifiée, 0 erreur", out.getvalue())
        self.assertEqual(FollowUp.objects.filter(validation_status="approved").count(), validated)
        self.assertEqual([check.line() for check in collect_demo_checks(simulate=False) if not check.ok], [])

    def test_second_setup_without_reset_changes_nothing(self):
        lines = run_demo_setup()
        self.assertIn("297 reçues, 0 nouvelle, 0 modifiée, 0 erreur", " ".join(lines))
        self.assertEqual(get_user_model().objects.filter(username__startswith="coop.").count(), 16)

    def test_if_empty_option_skips_a_loaded_base(self):
        out = StringIO()
        call_command("demo_setup", "--si-vide", stdout=out)
        self.assertIn("Démonstration déjà chargée", out.getvalue())

    def test_verifier_demo_command(self):
        out = StringIO()
        call_command("verifier_demo", stdout=out)
        self.assertIn("Tout est OK", out.getvalue())
        self.assertNotIn("ÉCART", out.getvalue())

    def test_verifier_demo_reports_a_gap_and_fails(self):
        FollowUp.objects.filter(commitment__code="ESP-01").delete()
        out = StringIO()
        with self.assertRaises(CommandError):
            call_command("verifier_demo", "--sans-simulation", stdout=out)
        self.assertIn("ÉCART   Avancement moyen (%) : attendu 42, obtenu", out.getvalue())


class DemoRefusedTests(TestCase):
    @override_settings(DEMO_MODE=False)
    def test_demo_setup_refuses_without_demo_mode(self):
        with self.assertRaisesMessage(CommandError, "Démonstration désactivée (DEMO_MODE=0)"):
            call_command("demo_setup", "--reset", stdout=StringIO())
        self.assertFalse(Cooperative.objects.exists())
        self.assertFalse(MockSubmission.objects.filter(asset_uid=get_form("suivi").mock_uid).exists())

    def test_hosted_demo_refuses_the_password_published_with_the_code(self):
        with self.settings(DEMO_MODE=True, PUBLIC_URL="https://demo.exemple.org",
                           DEMO_PASSWORD=settings.DEFAULT_DEMO_PASSWORD):
            with self.assertRaisesMessage(CommandError, "écrivez un autre DEMO_PASSWORD"):
                call_command("demo_setup", stdout=StringIO())
        self.assertFalse(Cooperative.objects.exists())
        self.assertFalse(get_user_model().objects.exists())

    @override_settings(DEMO_MODE=True, PUBLIC_URL="https://demo.exemple.org", DEMO_PASSWORD=HOSTED_PASSWORD)
    def test_hosted_demo_loads_with_its_own_password(self):
        call_command("demo_setup", stdout=StringIO())

        self.assertTrue(self.client.login(username="coop.esp", password=HOSTED_PASSWORD))
        self.assertFalse(self.client.login(username="admin", password=settings.DEFAULT_DEMO_PASSWORD))
