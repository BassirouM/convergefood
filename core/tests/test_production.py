"""`python manage.py verifier_production` : avant d'ouvrir aux utilisateurs, une ligne OK, À FAIRE ou ATTENTION
par point, et un code de sortie 1 tant qu'un point bloquant reste à faire."""
import os
import re
import tempfile
import time
from io import StringIO
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils.crypto import get_random_string

from core import production

PRODUCTION = dict(
    DEBUG=False, DEMO_MODE=False, PUBLIC_MODE=False, PUBLIC_URL="https://suivi.exemple.org",
    ALLOWED_HOSTS=["suivi.exemple.org"], SECRET_KEY="r7-Qe1%vB9zK2mXc4LpW8sNdT6hYaUf3GjE5oIbV0kRw_tZx-Hs4nDq8LmP2c",
    SECURE_SSL_REDIRECT=True, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True, SECURE_HSTS_SECONDS=2592000,
)


def statuses(**options) -> dict[str, str]:
    return {check.key: check.status for check in production.run_checks(**options)}


class ProductionCheckTests(TestCase):
    def setUp(self):
        static = tempfile.TemporaryDirectory()
        self.addCleanup(static.cleanup)
        self.static_root = Path(static.name)
        (self.static_root / "staticfiles.json").write_text("{}", encoding="utf-8")
        get_user_model().objects.create_superuser("chef.pam", password=get_random_string(24))

    def run_command(self, *args) -> str:
        out = StringIO()
        call_command("verifier_production", *args, stdout=out)
        return out.getvalue()

    def test_production_settings_are_ready(self):
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            output = self.run_command()

        self.assertIn("Rien de bloquant", output)
        self.assertNotIn("À FAIRE", output)

    def test_demo_mode_must_be_switched_off(self):
        with self.settings(**{**PRODUCTION, "DEMO_MODE": True}, STATIC_ROOT=self.static_root):
            self.assertEqual(statuses()["demo"], production.TODO)
            with self.assertRaises(CommandError):
                self.run_command()

    def test_the_site_address_must_be_https(self):
        with self.settings(**{**PRODUCTION, "PUBLIC_URL": ""}, STATIC_ROOT=self.static_root):
            self.assertEqual(statuses()["https"], production.TODO)

    def test_static_files_must_be_prepared(self):
        (self.static_root / "staticfiles.json").unlink()
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            check = next(item for item in production.run_checks() if item.key == "static")
        self.assertEqual(check.status, production.TODO)
        self.assertIn("collectstatic", check.advice)

    def test_a_demo_account_with_the_demo_password_blocks(self):
        get_user_model().objects.create_user("coop.esp", password=settings.DEMO_PASSWORD)
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            check = next(item for item in production.run_checks() if item.key == "demo_accounts")
        self.assertEqual(check.status, production.TODO)
        self.assertIn("coop.esp", check.text)

    def test_a_real_account_named_like_a_demo_one_is_not_blocked(self):
        get_user_model().objects.create_user("admin", password="Un-autre-mot-de-passe-solide-2027")
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            self.assertEqual(statuses()["demo_accounts"], production.OK)

    def test_an_active_super_administrator_is_needed(self):
        get_user_model().objects.filter(username="chef.pam").update(is_active=False)
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            self.assertEqual(statuses()["superuser"], production.TODO)

    def test_django_deployment_warnings_block(self):
        with self.settings(**{**PRODUCTION, "SESSION_COOKIE_SECURE": False}, STATIC_ROOT=self.static_root):
            check = next(item for item in production.run_checks() if item.key == "django")
        self.assertEqual(check.status, production.TODO)
        self.assertIn("security.W012", check.text)

    def test_missing_email_and_kobo_are_warnings_only(self):
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root, EMAIL_HOST="localhost", KOBO_MODE="mock"):
            found = statuses()
        self.assertEqual((found["email"], found["kobo"]), (production.WARN, production.WARN))

    def test_live_kobo_names_the_missing_forms(self):
        live = dict(KOBO_MODE="live", KOBO_TOKEN="jeton", KOBO_ASSET_UID="aSuivi", KOBO_ASSET_UID_STOCK="",
                    KOBO_ASSET_UID_PRIX="aPrix", KOBO_ASSET_UID_SBCC="", KOBO_WEBHOOK_TOKEN="x" * 40)
        with self.settings(**PRODUCTION, **live, STATIC_ROOT=self.static_root):
            check = next(item for item in production.run_checks() if item.key == "kobo")
        self.assertEqual(check.status, production.WARN)
        self.assertIn("KOBO_ASSET_UID_STOCK", check.text)
        self.assertIn("KOBO_ASSET_UID_SBCC", check.text)

    def test_a_backup_older_than_a_day_is_a_warning(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old = Path(folder.name) / "convergefood-sauvegarde-20270416-013000.zip"
        old.write_bytes(b"zip")
        three_days_ago = time.time() - 3 * 24 * 3600
        os.utime(old, (three_days_ago, three_days_ago))
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root):
            self.assertEqual(statuses(backups=Path(folder.name))["backups"], production.WARN)
            (Path(folder.name) / "convergefood-sauvegarde-20270419-013000.zip").write_bytes(b"zip")
            self.assertEqual(statuses(backups=Path(folder.name))["backups"], production.OK)

    @skipUnless(os.name == "posix", "les droits de fichier Unix n'existent pas sous Windows")
    def test_an_env_file_readable_by_others_is_a_warning(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env_file = Path(folder.name) / ".env"
        env_file.write_text("SECRET_KEY=x\n", encoding="utf-8")
        env_file.chmod(0o644)
        with self.settings(**PRODUCTION, STATIC_ROOT=self.static_root, ENV_FILE=env_file):
            self.assertEqual(statuses()["env_file"], production.WARN)


class ProductionTemplateTests(TestCase):
    """deploy/production.env.exemple ne garde que des réglages que l'application ou Docker lisent vraiment."""

    def setUp(self):
        self.template = (Path(settings.BASE_DIR) / "deploy" / "production.env.exemple").read_text(encoding="ascii")
        self.keys = set(re.findall(r"^#? ?([A-Z_]+)=", self.template, flags=re.M))

    def test_every_setting_of_the_template_is_read_by_the_application_or_by_docker(self):
        source = (Path(settings.BASE_DIR) / "convergefood" / "settings.py").read_text(encoding="utf-8")
        read_by_settings = set(re.findall(r'env_(?:str|bool|list|int)\("([A-Z_]+)"', source))
        compose = (Path(settings.BASE_DIR) / "deploy" / "compose.yml").read_text(encoding="utf-8")
        read_by_docker = set(re.findall(r"\$\{([A-Z_]+)", compose))

        self.assertEqual(self.keys - read_by_settings - read_by_docker, set())

    def test_every_variable_docker_asks_for_is_in_the_template(self):
        compose = (Path(settings.BASE_DIR) / "deploy" / "compose.yml").read_text(encoding="utf-8")

        self.assertLessEqual(set(re.findall(r"\$\{([A-Z_]+)", compose)), self.keys)

    def test_the_template_switches_the_demonstration_off(self):
        self.assertIn("\nDEMO_MODE=0\n", self.template)
        self.assertIn("\nDEMO_QUICK_LOGIN=0\n", self.template)
