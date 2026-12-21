"""Le code qui tourne, affiché. Le site de test et le site de production disent avec quel code ils tournent : après
chaque mise à jour, les deux montrent le même, et la formation se fait sur les écrans de la production."""
import os
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.test import TestCase, override_settings

from core.source import head_commit, head_day
from core.templatetags.fr import date_fr

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # l'arbre vide, connu de git sans être écrit


class CachedCodeMixin:
    def setUp(self):
        super().setUp()
        for cached in (head_commit, head_day):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)


@skipUnless(shutil.which("git"), "git absent : rien à lire")
class CodeDayTests(CachedCodeMixin, TestCase):
    def test_the_day_and_the_commit_in_place_are_read_from_git(self):
        folder = Path(tempfile.mkdtemp(prefix="code-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        moment = "2026-03-01T10:00:00+01:00"
        env = {**os.environ, "GIT_AUTHOR_DATE": moment, "GIT_COMMITTER_DATE": moment, "GIT_AUTHOR_NAME": "Essai",
               "GIT_AUTHOR_EMAIL": "essai", "GIT_COMMITTER_NAME": "Essai",
               "GIT_COMMITTER_EMAIL": "essai"}
        subprocess.run(["git", "init", "-q"], cwd=folder, check=True, capture_output=True, env=env)
        commit = subprocess.run(["git", "commit-tree", EMPTY_TREE, "-m", "essai"], cwd=folder, check=True,
                                capture_output=True, text=True, env=env).stdout.strip()
        subprocess.run(["git", "update-ref", "HEAD", commit], cwd=folder, check=True, capture_output=True, env=env)

        with override_settings(BASE_DIR=folder):
            self.assertEqual((head_commit(), head_day()), (commit[:12], date(2026, 3, 1)))


class NoGitTests(CachedCodeMixin, TestCase):
    def test_without_git_the_code_is_unknown(self):
        with mock.patch("core.source.subprocess.run", side_effect=FileNotFoundError("git")):
            self.assertEqual((head_commit(), head_day()), ("", None))


class ShownCodeTests(TestCase):
    def test_the_health_page_names_the_code_in_place(self):
        with mock.patch("core.views_health.head_commit", return_value="21f3bdf0a1b2"):
            body = self.client.get("/sante/").json()

        self.assertEqual(body, {"etat": "ok", "base": "ok", "version": settings.APP_VERSION, "code": "21f3bdf0a1b2"})

    def test_the_about_page_gives_the_day_and_the_commit_of_the_code(self):
        day = date(2026, 12, 21)
        with (mock.patch("core.views_about.head_commit", return_value="21f3bdf0a1b2"),
              mock.patch("core.views_about.head_day", return_value=day)):
            page = self.client.get("/a-propos/")

        self.assertContains(page, f"Version {settings.APP_VERSION}, code du {date_fr(day)} (21f3bdf).")

    def test_without_git_the_about_page_gives_the_version_only(self):
        with (mock.patch("core.views_about.head_commit", return_value=""),
              mock.patch("core.views_about.head_day", return_value=None)):
            page = self.client.get("/a-propos/")

        self.assertContains(page, f"Version {settings.APP_VERSION}.")
        self.assertNotContains(page, f"Version {settings.APP_VERSION}, code")
