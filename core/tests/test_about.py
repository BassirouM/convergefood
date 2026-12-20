"""Code source ouvert. Licence, page « À propos et code source » ouverte à tous, archive à télécharger."""
import io
import posixpath
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings

from core.demo import run_demo_setup
from core.source import (MANAGEMENT, PUBLISHING, README_SCREENSHOTS, WORK_LOG, _kept, head_commit, prepare_archive,
                         source_archive, source_files)
from core.testing import close_response


# Téléchargé en archive depuis GitHub, le projet n'a pas de dossier .git : sans la liste des fichiers suivis, il n'y a
# ni archive du code source ni liste des fichiers publiés à contrôler. La page « À propos » le dit alors (test plus bas).
needs_git = skipUnless(source_files(), "copie sans git : pas d'archive du code source à contrôler")


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class AboutPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_page_is_open_without_an_account(self):
        response = self.client.get("/a-propos/")
        self.assertContains(response, "À propos et code source")
        self.assertContains(response, "licence MIT")
        for component in ("Django", "waitress", "openpyxl", "Atkinson Hyperlegible", "Lucide"):
            self.assertContains(response, component)
        self.assertContains(response, 'href="/connexion/"')

    @needs_git
    def test_page_offers_the_source_archive(self):
        self.assertContains(self.client.get("/a-propos/"), 'href="/a-propos/code-source.zip"')

    def test_page_is_open_to_every_account_even_while_waiting_for_access(self):
        for username in ("suivi.maroua", "coop.esp", "membre.esp", "demande.esp"):
            with self.subTest(username=username):
                self.client.force_login(get_user_model().objects.get(username=username))
                self.assertEqual(self.client.get("/a-propos/").status_code, 200)

    def test_login_page_and_user_menu_lead_to_the_page(self):
        self.assertContains(self.client.get("/connexion/"), 'href="/a-propos/"')
        self.client.force_login(get_user_model().objects.get(username="suivi.maroua"))
        self.assertContains(self.client.get("/"), 'href="/a-propos/"')


class SourceArchiveTests(TestCase):
    @needs_git
    def test_archive_holds_the_application_and_its_licence(self):
        response = self.client.get("/a-propos/code-source.zip")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        name = f"convergefood-{settings.APP_VERSION}-code-source.zip"
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="{name}"')
        names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
        root = f"convergefood-{settings.APP_VERSION}/"
        self.assertTrue(all(entry.startswith(root) for entry in names))
        for expected in ("manage.py", "LICENSE", "requirements.txt", ".env.exemple", "DEMARRER.bat",
                         "core/views_share.py", "outils/mettre_en_ligne.py"):
            self.assertIn(root + expected, names)

    @needs_git
    def test_archive_leaves_out_secrets_local_data_and_the_build_kit(self):
        names = source_files()
        self.assertTrue(names)
        for name in names:
            with self.subTest(name=name):
                self.assertNotEqual(name, ".env")
                self.assertFalse(name.startswith((".venv/", "instance/", "staticfiles/", ".claude/", "outils_kit/",
                                                  ".git/", ".playwright-mcp/", "_essai_installation/")))
                self.assertNotIn(name, ("CLAUDE.md", "PROMPT.md", "LANCER_LA_CONSTRUCTION.bat",
                                        "PREPARER_POUR_CLAUDE_DESKTOP.bat", "LISEZ-MOI.txt", "ETAT_CONSTRUCTION.txt"))
                self.assertNotIn(name, ("SPEC.md", "PLAN.md", "PROGRESS.md", "DECISIONS.md", "REFONTE.md",
                                        "FINAL_REPORT.md"))
                self.assertNotRegex(name, r"COUT_ESTIMATIF|cout_estimatif|formules_excel|cost_estimate|"
                                          r"PROPOSITION_PARTENAIRES")
                self.assertNotIn(name, ("ENVOYER_SUR_GITHUB.bat", "core/tests/test_upload_file.py"))
                self.assertFalse(name.endswith((".sqlite3", ".pyc", ".log", ".exe")))

    @needs_git
    def test_untracked_files_are_never_published(self):
        stray = settings.BASE_DIR / "zz_fichier_non_suivi_test.txt"
        stray.write_text("ne doit pas partir dans l'archive", encoding="utf-8")
        self.addCleanup(stray.unlink, missing_ok=True)
        self.assertNotIn(stray.name, source_files())

    def test_secret_like_files_are_refused_even_if_tracked_by_mistake(self):
        for name in (".env", ".env.production", "config/.env.local", "instance/db.sqlite3", "media/visites/a.jpg",
                     "convergefood/media/b.png", "cle.sqlite3"):
            with self.subTest(name=name):
                self.assertFalse(_kept(name))
        for name in (".env.exemple", "core/views.py", "assets/fonts/OFL.txt"):
            with self.subTest(name=name):
                self.assertTrue(_kept(name))

    @override_settings(DEMO_MODE=True)
    def test_without_git_there_is_no_archive_and_the_page_says_so(self):
        source_archive.cache_clear()
        self.addCleanup(source_archive.cache_clear)
        with mock.patch("core.source._git_files", return_value=[]):
            page = self.client.get("/a-propos/")
            download = self.client.get("/a-propos/code-source.zip")
        self.assertContains(page, "L'archive du code n'est pas disponible sur cette installation")
        self.assertNotContains(page, 'href="/a-propos/code-source.zip"')
        self.assertEqual(download.status_code, 404)


class ArchiveFolderTests(SimpleTestCase):
    def test_tests_never_read_the_archive_prepared_for_the_site(self):
        self.assertTrue(Path(settings.SOURCE_ARCHIVE_DIR).is_relative_to(tempfile.gettempdir()))


class PreparedArchiveTests(TestCase):
    """La mise à jour prépare l'archive une fois, sur le disque. Le site l'envoie telle quelle : il n'a plus à la
    refaire à chaque redémarrage, ce qui bloquait un hébergement à un seul processus une vingtaine de secondes."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="archive-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        override = override_settings(SOURCE_ARCHIVE_DIR=self.folder)
        override.enable()
        self.addCleanup(override.disable)
        for cached in (source_archive, head_commit):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)

    @needs_git
    def test_the_prepared_archive_is_a_file_named_after_the_commit_in_place(self):
        path = prepare_archive(settings.APP_VERSION)

        self.assertRegex(head_commit(), r"^[0-9a-f]{12}$")
        self.assertEqual((path.parent, path.name), (self.folder, f"code-source-{head_commit()}.zip"))
        with zipfile.ZipFile(path) as archive:
            names = {name.split("/", 1)[1] for name in archive.namelist()}
        self.assertEqual(names, set(source_files()))

    @needs_git
    def test_the_download_sends_the_prepared_file_without_building_it_again(self):
        expected = prepare_archive(settings.APP_VERSION).read_bytes()

        with mock.patch("core.views_about.source_archive", side_effect=AssertionError("archive refaite")):
            response = self.client.get("/a-propos/code-source.zip")
            sent = b"".join(response.streaming_content)
        close_response(response)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/zip")
        name = f"convergefood-{settings.APP_VERSION}-code-source.zip"
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="{name}"')
        self.assertEqual(sent, expected)

    @needs_git
    def test_an_archive_prepared_for_another_commit_is_not_sent(self):
        (self.folder / "code-source-000000000000.zip").write_bytes(b"ancienne archive")

        response = self.client.get("/a-propos/code-source.zip")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(response.content)))

    @needs_git
    def test_preparing_again_removes_the_archives_of_older_commits(self):
        (self.folder / "code-source-000000000000.zip").write_bytes(b"ancienne archive")

        path = prepare_archive(settings.APP_VERSION)

        self.assertEqual([entry.name for entry in self.folder.iterdir()], [path.name])

    def test_without_git_nothing_is_prepared(self):
        with mock.patch("core.source._git_files", return_value=[]):
            self.assertIsNone(prepare_archive(settings.APP_VERSION))

        self.assertEqual(list(self.folder.iterdir()), [])

    @needs_git
    def test_the_command_prepares_the_archive_and_says_so(self):
        out = io.StringIO()

        call_command("preparer_archive", stdout=out)

        self.assertIn("Archive du code source prête", out.getvalue())
        self.assertEqual([entry.name for entry in self.folder.iterdir()], [f"code-source-{head_commit()}.zip"])

    def test_the_command_reports_a_disk_error_and_lets_the_update_go_on(self):
        out = io.StringIO()

        with mock.patch("core.management.commands.preparer_archive.prepare_archive", side_effect=OSError("disque plein")):
            call_command("preparer_archive", stdout=out)

        self.assertIn("non préparée", out.getvalue())
        self.assertIn("disque plein", out.getvalue())

    def test_the_command_does_not_fail_without_git(self):
        out = io.StringIO()

        with mock.patch("core.source._git_files", return_value=[]):
            call_command("preparer_archive", stdout=out)

        self.assertIn("pas d'archive", out.getvalue())
        self.assertEqual(list(self.folder.iterdir()), [])


class PublicRepositoryTests(SimpleTestCase):
    """Le dépôt public se suffit : ses documents ne renvoient qu'à des fichiers publiés avec lui."""

    LOCAL_LINK = re.compile(r'\]\(([^)#\s]+)[^)]*\)|src="([^"]+)"')
    TEXT = (".md", ".py", ".html", ".txt", ".bat", ".sh", ".yml", ".css", ".js")
    # demo/ est une référence que l'application ne modifie pas ; les deux autres fichiers énoncent la règle elle-même.
    NAMES_ALLOWED_IN = ("demo/", "core/source.py", "core/tests/test_about.py")

    def setUp(self):
        self.published = source_files()

    def is_published(self, target: str) -> bool:
        return target in self.published or any(name.startswith(target.rstrip("/") + "/") for name in self.published)

    @needs_git
    def test_documents_only_link_to_published_files(self):
        for name in (name for name in self.published if name.endswith(".md")):
            text = (settings.BASE_DIR / name).read_text(encoding="utf-8")
            for match in self.LOCAL_LINK.finditer(text):
                target = match.group(1) or match.group(2)
                if "://" in target or target.startswith("mailto:"):
                    continue
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
                with self.subTest(document=name, link=target):
                    self.assertTrue(self.is_published(resolved), f"{resolved} n'est pas publié")

    @needs_git
    def test_no_published_file_names_a_file_kept_out_of_the_publication(self):
        hidden = {posixpath.basename(name) for name in WORK_LOG | MANAGEMENT | PUBLISHING}
        for name in self.published:
            if not name.endswith(self.TEXT) or name.startswith(self.NAMES_ALLOWED_IN):
                continue
            text = (settings.BASE_DIR / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertEqual(sorted(word for word in hidden if word in text), [])

    @needs_git
    def test_the_screenshots_of_the_readme_are_published(self):
        readme = (settings.BASE_DIR / "README.md").read_text(encoding="utf-8")
        shown = set(re.findall(r"docs/captures/[\w-]+\.png", readme))

        self.assertEqual(shown, README_SCREENSHOTS)
        self.assertLessEqual(shown, set(self.published))

    def test_the_automatic_check_runs_the_tests_and_the_server_script(self):
        workflow = (settings.BASE_DIR / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")

        self.assertIn("python manage.py test", workflow)
        self.assertIn("sh deploy/installer.sh --adresse localhost --demo", workflow)
        self.assertIn("contents: read", workflow)
