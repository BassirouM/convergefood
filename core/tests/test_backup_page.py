"""Page « Sauvegarde » : le super administrateur télécharge une archive de la base et des fichiers envoyés. Rien
ne reste sur le serveur, et le téléchargement est écrit dans le journal."""
import io
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest import mock, skipUnless

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import connection
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from core import audit, backup
from core import permissions as perms
from core.models import AuditEntry, UserProfile

ON_SQLITE = connection.vendor == "sqlite"
MEDIA = tempfile.mkdtemp(prefix="cf-sauvegarde-media-")
PAGE = "/sauvegarde/"
ADMINISTRATOR = "coordination@exemple.org"


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=False)
class BackupPageTests(TransactionTestCase):
    """Sans transaction autour du test : c'est la situation d'une vraie requête."""

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        users = get_user_model().objects
        self.administrator = users.create_superuser(ADMINISTRATOR)
        self.office = users.create_user("bureau@exemple.org")
        UserProfile.objects.create(user=self.office, role=perms.SUIVI, display_name="Sous-bureau")
        Path(MEDIA, "preuves").mkdir(exist_ok=True)
        Path(MEDIA, "preuves", "visite.jpg").write_bytes(b"photo de preuve")
        work = tempfile.TemporaryDirectory(prefix="cf-sauvegarde-travail-")
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def download(self):
        """Le téléchargement, lu en entier puis refermé, comme le fait un navigateur."""
        (self.work / "telechargement").mkdir(exist_ok=True)
        with mock.patch("core.views_backup.work_folder", return_value=self.work / "telechargement"):
            response = self.client.post(PAGE)
        # Lire jusqu'au bout referme la réponse, comme le fait un serveur : c'est là que le ménage se fait.
        body = b"".join(response.streaming_content) if response.streaming else response.content
        return response, body

    def test_the_super_administrator_is_offered_the_download(self):
        self.client.force_login(self.administrator)

        response = self.client.get(PAGE)

        self.assertContains(response, "Télécharger une sauvegarde")
        self.assertContains(response, "Gardez ce fichier en lieu sûr")

    def test_the_menu_shows_the_page_to_the_super_administrator_only(self):
        self.client.force_login(self.administrator)
        self.assertContains(self.client.get("/"), f'href="{PAGE}"')

        self.client.force_login(self.office)
        self.assertNotContains(self.client.get("/"), f'href="{PAGE}"')

    def test_other_accounts_are_refused_and_no_archive_is_made(self):
        self.client.force_login(self.office)

        with mock.patch.object(backup, "create") as create:
            self.assertEqual(self.client.get(PAGE).status_code, 403)
            self.assertEqual(self.client.post(PAGE).status_code, 403)

        create.assert_not_called()

    def test_without_a_session_the_page_sends_to_the_sign_in(self):
        response = self.client.post(PAGE)

        self.assertEqual(response.status_code, 302)
        self.assertIn("/connexion/", response["Location"])

    def test_opening_the_page_makes_no_archive(self):
        self.client.force_login(self.administrator)

        with mock.patch.object(backup, "create") as create:
            self.client.get(PAGE)

        create.assert_not_called()

    def test_the_download_is_a_readable_archive_with_the_base_and_the_files(self):
        self.client.force_login(self.administrator)

        response, body = self.download()

        self.assertEqual(response.status_code, 200)
        self.assertRegex(response["Content-Disposition"],
                         r'^attachment; filename="convergefood-sauvegarde-\d{8}-\d{6}\.zip"$')
        self.assertEqual(response["Content-Type"], "application/zip")
        self.assertIn("no-store", response["Cache-Control"])
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            names = archive.namelist()
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("media/preuves/visite.jpg"), b"photo de preuve")
        self.assertIn("LISEZ-MOI.txt", names)
        self.assertTrue({backup.SQLITE_NAME, backup.POSTGRES_NAME} & set(names))

    @skipUnless(ON_SQLITE, "lit la copie SQLite de l'archive")
    def test_the_downloaded_base_holds_no_open_session(self):
        """Qui trouverait l'archive ne doit pas pouvoir reprendre la session de quelqu'un."""
        self.client.force_login(self.administrator)
        self.assertEqual(Session.objects.count(), 1)

        _, body = self.download()

        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            archive.extract(backup.SQLITE_NAME, self.work)
        copy = sqlite3.connect(self.work / backup.SQLITE_NAME)
        try:
            sessions = copy.execute("SELECT COUNT(*) FROM django_session").fetchone()[0]
            accounts = copy.execute("SELECT COUNT(*) FROM auth_user").fetchone()[0]
        finally:
            copy.close()
        self.assertEqual(sessions, 0)
        self.assertEqual(accounts, 2)
        key = self.client.session.session_key.encode()
        self.assertNotIn(key, (self.work / backup.SQLITE_NAME).read_bytes())

    def test_the_download_leaves_the_sessions_of_the_site_open(self):
        self.client.force_login(self.administrator)

        self.download()

        self.assertEqual(Session.objects.count(), 1)
        self.assertEqual(self.client.get(PAGE).status_code, 200)

    @skipUnless(ON_SQLITE, "lit la copie SQLite de l'archive")
    def test_the_backup_kept_on_the_server_keeps_the_sessions(self):
        """La sauvegarde de nuit ne quitte pas le serveur : restaurée, elle ne déconnecte personne."""
        self.client.force_login(self.administrator)

        made = backup.create(self.work / "nuit")

        with zipfile.ZipFile(made.archive) as archive:
            archive.extract(backup.SQLITE_NAME, self.work)
            notice = archive.read("LISEZ-MOI.txt").decode("utf-8")
        copy = sqlite3.connect(self.work / backup.SQLITE_NAME)
        try:
            sessions = copy.execute("SELECT COUNT(*) FROM django_session").fetchone()[0]
        finally:
            copy.close()
        self.assertEqual(sessions, 1)
        self.assertNotIn("Sessions ouvertes", notice)

    def test_the_downloaded_archive_says_that_everyone_signs_in_again_after_a_restore(self):
        self.client.force_login(self.administrator)

        _, body = self.download()

        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            notice = archive.read("LISEZ-MOI.txt").decode("utf-8")
        self.assertIn("Sessions ouvertes : non comprises. Après une restauration, chacun se reconnecte.", notice)

    def test_nothing_stays_on_the_server_after_the_download(self):
        self.client.force_login(self.administrator)

        self.download()

        self.assertFalse((self.work / "telechargement").exists())

    def test_the_download_is_written_in_the_journal(self):
        self.client.force_login(self.administrator)

        self.download()

        entry = AuditEntry.objects.get(action=AuditEntry.BACKUP_DOWNLOADED)
        self.assertEqual(entry.actor, self.administrator)
        self.assertEqual(audit.sentence(entry), f"{ADMINISTRATOR} a téléchargé une sauvegarde")
        self.assertRegex(entry.detail, r"^convergefood-sauvegarde-\d{8}-\d{6}\.zip")

    def test_a_backup_that_fails_is_explained_and_leaves_nothing(self):
        self.client.force_login(self.administrator)

        with mock.patch.object(backup, "create", side_effect=backup.BackupError("la base est restée occupée trop longtemps")):
            response, body = self.download()

        self.assertEqual(response.status_code, 503)
        self.assertIn("La sauvegarde n'a pas pu être faite : la base est restée occupée trop longtemps.",
                      body.decode().replace("\u00a0", " ").replace("&#x27;", "'").replace("&nbsp;", " "))
        self.assertFalse((self.work / "telechargement").exists())
        self.assertFalse(AuditEntry.objects.filter(action=AuditEntry.BACKUP_DOWNLOADED).exists())


class SessionsStayOutTests(SimpleTestCase):
    DATABASE = {"NAME": "convergefood", "USER": "convergefood", "HOST": "127.0.0.1", "PORT": "5432"}

    def test_a_postgresql_dump_to_download_leaves_the_session_rows_out(self):
        command, _ = backup.pg_dump_command(self.DATABASE, Path("base.dump"), "pg_dump", with_sessions=False)

        self.assertIn("--exclude-table-data=django_session", command)
        self.assertEqual(command[-1], "convergefood")

    def test_the_nightly_dump_keeps_everything(self):
        command, _ = backup.pg_dump_command(self.DATABASE, Path("base.dump"), "pg_dump")

        self.assertFalse([word for word in command if word.startswith("--exclude")])
