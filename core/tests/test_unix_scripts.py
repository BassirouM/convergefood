"""Linux et macOS : demarrer.sh et mettre_en_ligne.sh font ce que font DEMARRER.bat et METTRE_EN_LIGNE.bat sous
Windows. Le lien public n'est jamais ouvert pendant les tests."""
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

from outils import mettre_en_ligne

ROOT = Path(settings.BASE_DIR)
SCRIPTS = ("demarrer.sh", "mettre_en_ligne.sh", "outils/preparer_python.sh")
LAUNCHERS = ("demarrer.sh", "mettre_en_ligne.sh")


def git_bash() -> str | None:
    """Le bash qui sait lire un script : pas le lanceur de WSL de Windows, qui ouvrirait une autre machine."""
    found = shutil.which("bash")
    return None if not found or "system32" in found.lower() else found


class UnixScriptTests(SimpleTestCase):
    def test_scripts_are_bash_with_unix_line_endings_and_stop_at_the_first_error(self):
        for name in SCRIPTS:
            with self.subTest(name=name):
                raw = (ROOT / name).read_bytes()
                self.assertTrue(raw.startswith(b"#!/usr/bin/env bash\n"), raw[:40])
                self.assertNotIn(b"\r", raw)
                self.assertIn(b"set -eu", raw)

    def test_scripts_are_valid_bash(self):
        bash = git_bash()
        if bash is None:
            self.skipTest("bash introuvable")
        for name in SCRIPTS:
            with self.subTest(name=name):
                result = subprocess.run([bash, "-n", name], cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_launchers_can_be_run_directly_after_a_git_clone(self):
        listing = subprocess.run(["git", "ls-files", "-s", *LAUNCHERS], cwd=ROOT, capture_output=True, text=True)
        if listing.returncode != 0 or not listing.stdout.strip():
            self.skipTest("copie sans dépôt git")
        modes = {line.split()[3]: line.split()[0] for line in listing.stdout.splitlines()}
        self.assertEqual(modes, {name: "100755" for name in LAUNCHERS})

    def test_both_launchers_prepare_python_the_same_way(self):
        helper = (ROOT / "outils/preparer_python.sh").read_text(encoding="utf-8")
        for step in ("(3, 12)", "-m venv .venv", ".venv/bin/python", "pip install", "requirements.txt",
                     "cp .env.exemple .env"):
            with self.subTest(step=step):
                self.assertIn(step, helper)
        for name in LAUNCHERS:
            with self.subTest(name=name):
                self.assertIn(". outils/preparer_python.sh", (ROOT / name).read_text(encoding="utf-8"))

    def test_demarrer_runs_the_steps_of_demarrer_bat_then_the_server(self):
        text = (ROOT / "demarrer.sh").read_text(encoding="utf-8")
        steps = ("manage.py migrate --noinput", "manage.py collectstatic --noinput", "manage.py demo_setup --si-vide",
                 "-m waitress --listen=127.0.0.1:")
        positions = [text.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))

    def test_mettre_en_ligne_hands_over_to_the_python_tool(self):
        self.assertIn('"$PY" outils/mettre_en_ligne.py', (ROOT / "mettre_en_ligne.sh").read_text(encoding="utf-8"))


class CloudflaredOutsideWindowsTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tools = Path(folder.name)
        for patcher in (mock.patch.object(mettre_en_ligne, "TOOLS_DIR", self.tools),
                        mock.patch.object(mettre_en_ligne, "WINDOWS", False),
                        mock.patch.object(mettre_en_ligne.shutil, "which", return_value=None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_cloudflared_is_taken_from_the_outils_folder_without_exe(self):
        (self.tools / "cloudflared.exe").write_bytes(b"")
        self.assertIsNone(mettre_en_ligne.find_cloudflared())

        (self.tools / "cloudflared").write_bytes(b"")
        self.assertEqual(mettre_en_ligne.find_cloudflared(), str(self.tools / "cloudflared"))

    def test_nothing_is_installed_or_downloaded_and_the_way_to_install_it_is_given(self):
        said = []
        with mock.patch.object(mettre_en_ligne, "say", said.append), \
                mock.patch.object(mettre_en_ligne.subprocess, "run") as run, \
                mock.patch.object(mettre_en_ligne.urllib.request, "urlretrieve") as download:
            self.assertIsNone(mettre_en_ligne.install_cloudflared())

        run.assert_not_called()
        download.assert_not_called()
        self.assertIn("brew install cloudflared", " ".join(said))
        self.assertIn("outils/cloudflared", " ".join(said))

    def test_on_windows_the_exe_is_still_found(self):
        with mock.patch.object(mettre_en_ligne, "WINDOWS", True):
            (self.tools / "cloudflared.exe").write_bytes(b"")
            self.assertEqual(mettre_en_ligne.find_cloudflared(), str(self.tools / "cloudflared.exe"))
