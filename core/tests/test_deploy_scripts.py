"""Les scripts du serveur (deploy/*.sh), essayés ici avec un faux Docker : les réglages sont écrits une seule fois,
les secrets sont propres au serveur et jamais affichés, et la démonstration en ligne reçoit son propre mot de passe."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

from kobo.mock_api import DEFAULT_MOCK_TOKEN

DEPLOY = Path(settings.BASE_DIR) / "deploy"
SHELL = shutil.which("sh")
SCRIPTS = ("preparer_serveur.sh", "installer.sh", "demarrer.sh")
COMPOSE = "compose -f deploy/compose.yml"
# Faux Docker : il note chaque appel, donne un conteneur à « ps -q » et un état de santé à « inspect ».
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$FAKE_DOCKER_LOG"
case "$*" in
  *"ps -q app"*) echo "conteneur-app" ;;
  inspect*) echo "${FAKE_HEALTH:-healthy}" ;;
esac
"""
FAKE_SLEEP = "#!/bin/sh\nexit 0\n"
HEX_48 = re.compile(r"[0-9a-f]{48}")
HEX_64 = re.compile(r"[0-9a-f]{64}")
READABLE_PASSWORD = re.compile(r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}")


class ScriptFileTests(SimpleTestCase):
    def test_scripts_use_unix_line_endings_and_stop_at_the_first_error(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                content = (DEPLOY / name).read_bytes()
                self.assertNotIn(b"\r", content)
                self.assertTrue(content.startswith(b"#!/bin/sh\n"))
                self.assertRegex(content.decode("utf-8"), r"(?m)^set -eu?$")

    @skipUnless(SHELL, "pas d'interpréteur sh sur cet ordinateur")
    def test_scripts_are_valid_shell(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                result = subprocess.run([SHELL, "-n", str(DEPLOY / name)], capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_messages_shown_in_a_terminal_have_no_accents(self):
        """Un terminal Windows relié au serveur affiche mal les accents : les messages n'en ont pas."""
        for name in ("preparer_serveur.sh", "installer.sh"):
            for line in (DEPLOY / name).read_text(encoding="utf-8").splitlines():
                if line.lstrip().startswith(("echo ", "printf ")):
                    with self.subTest(script=name, line=line.strip()[:60]):
                        self.assertTrue(line.isascii())

    def test_secrets_stay_out_of_the_docker_image(self):
        ignored = (Path(settings.BASE_DIR) / ".dockerignore").read_text(encoding="utf-8").split()

        self.assertIn("**/.env", ignored)


@skipUnless(SHELL, "pas d'interpréteur sh sur cet ordinateur")
class InstallerTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name) / "projet"
        (self.project / "deploy").mkdir(parents=True)
        for name in ("installer.sh", "production.env.exemple", "compose.yml"):
            shutil.copyfile(DEPLOY / name, self.project / "deploy" / name)
        self.bin = Path(folder.name) / "bin"
        self.bin.mkdir()
        for name, content in (("docker", FAKE_DOCKER), ("sleep", FAKE_SLEEP)):
            (self.bin / name).write_text(content, encoding="ascii", newline="\n")
            (self.bin / name).chmod(0o755)
        self.log = Path(folder.name) / "docker.log"
        self.env_file = self.project / "deploy" / ".env"

    def install(self, *arguments: str, health: str = "healthy") -> subprocess.CompletedProcess:
        environment = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                       "FAKE_DOCKER_LOG": self.log.as_posix(), "FAKE_HEALTH": health}
        return subprocess.run([SHELL, "deploy/installer.sh", *arguments], cwd=self.project, env=environment,
                              capture_output=True, text=True, timeout=120)

    def values(self) -> dict[str, str]:
        lines = self.env_file.read_text(encoding="ascii").splitlines()
        return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))

    def docker_calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def test_first_installation_asks_for_the_site_address(self):
        result = self.install()

        self.assertEqual(result.returncode, 2)
        self.assertIn("--adresse", result.stderr)
        self.assertFalse(self.env_file.exists())
        self.assertEqual(self.docker_calls(), [])

    def test_an_address_with_a_scheme_or_a_path_is_refused(self):
        for address in ("https://suivi.exemple.org", "suivi.exemple.org/", "suivi exemple.org"):
            with self.subTest(address=address):
                result = self.install("--adresse", address)

                self.assertEqual(result.returncode, 2)
                self.assertFalse(self.env_file.exists())

    def test_production_installation_writes_secrets_of_its_own_and_starts_docker(self):
        result = self.install("--adresse", "suivi.exemple.org")

        self.assertEqual(result.returncode, 0, result.stderr)
        values = self.values()
        self.assertEqual(values["SITE_ADDRESS"], "suivi.exemple.org")
        self.assertRegex(values["POSTGRES_PASSWORD"], HEX_48)
        self.assertRegex(values["SECRET_KEY"], HEX_64)
        self.assertEqual((values["DEMO_MODE"], values["DEMO_QUICK_LOGIN"]), ("0", "0"))
        self.assertNotIn("DEMO_PASSWORD", values)
        self.assertEqual(self.docker_calls()[0], f"{COMPOSE} up -d --build")
        self.assertFalse([call for call in self.docker_calls() if "demo_setup" in call])
        self.assertIn("Site : https://suivi.exemple.org/", result.stdout)

    def test_hosted_demo_gets_a_password_and_a_token_of_its_own(self):
        result = self.install("--adresse", "demo.exemple.org", "--demo")

        self.assertEqual(result.returncode, 0, result.stderr)
        values = self.values()
        self.assertEqual((values["DEMO_MODE"], values["DEMO_QUICK_LOGIN"], values["SECURE_HSTS_SECONDS"]),
                         ("1", "0", "0"))
        self.assertRegex(values["DEMO_PASSWORD"], READABLE_PASSWORD)
        self.assertNotEqual(values["DEMO_PASSWORD"], settings.DEFAULT_DEMO_PASSWORD)
        self.assertRegex(values["KOBO_MOCK_TOKEN"], HEX_48)
        self.assertNotEqual(values["KOBO_MOCK_TOKEN"], DEFAULT_MOCK_TOKEN)
        calls = self.docker_calls()
        self.assertLess(calls.index(f"{COMPOSE} up -d --build"),
                        calls.index(f"{COMPOSE} exec -T app python manage.py demo_setup --si-vide"))
        self.assertEqual(calls[-1], f"{COMPOSE} exec -T app python manage.py verifier_demo")

    def test_no_secret_is_ever_printed(self):
        result = self.install("--adresse", "demo.exemple.org", "--demo")

        values = self.values()
        for key in ("POSTGRES_PASSWORD", "SECRET_KEY", "DEMO_PASSWORD", "KOBO_MOCK_TOKEN"):
            with self.subTest(secret=key):
                self.assertNotIn(values[key], result.stdout + result.stderr)

    def test_a_second_run_keeps_every_setting(self):
        self.install("--adresse", "demo.exemple.org", "--demo")
        first = self.env_file.read_bytes()

        result = self.install()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.env_file.read_bytes(), first)
        self.assertEqual(self.docker_calls().count(f"{COMPOSE} up -d --build"), 2)
        self.assertIn("Site : https://demo.exemple.org/", result.stdout)

    def test_the_address_can_change_without_touching_the_secrets(self):
        self.install("--adresse", "provisoire.exemple.org")
        before = self.values()

        result = self.install("--adresse", "suivi.exemple.org")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.values(), {**before, "SITE_ADDRESS": "suivi.exemple.org"})

    def test_it_stops_when_the_application_never_becomes_healthy(self):
        result = self.install("--adresse", "suivi.exemple.org", health="starting")

        self.assertEqual(result.returncode, 1)
        self.assertIn("ne repond pas", result.stderr)
        self.assertFalse([call for call in self.docker_calls() if "manage.py" in call])

    @skipUnless(os.name == "posix", "les droits de fichier Unix n'existent pas sous Windows")
    def test_the_settings_file_is_readable_by_its_owner_only(self):
        self.install("--adresse", "suivi.exemple.org")

        self.assertEqual(self.env_file.stat().st_mode & 0o777, 0o600)
