"""Exploitation (contrôle de santé, journal borné, sauvegarde vérifiée)."""
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError, connection
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase, override_settings

from core import backup
from core.source import head_commit

ON_SQLITE = connection.vendor == "sqlite"


class HealthTests(TestCase):
    def test_health_answers_without_an_account_and_says_the_database_works(self):
        response = self.client.get("/sante/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"etat": "ok", "base": "ok", "version": settings.APP_VERSION,
                                           "code": head_commit()})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_health_says_503_without_any_detail_when_the_database_does_not_answer(self):
        with mock.patch.object(connection, "cursor", side_effect=OperationalError("mot-de-passe-de-la-base")):
            response = self.client.get("/sante/")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"etat": "panne", "base": "panne", "version": settings.APP_VERSION,
                                           "code": head_commit()})
        self.assertNotContains(response, "mot-de-passe", status_code=503)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_stays_reachable_in_http_from_the_server_itself_when_https_is_forced(self):
        client = Client()  # les réglages sont lus quand la chaîne de traitement se construit

        self.assertEqual(client.get("/connexion/").status_code, 301)
        self.assertEqual(client.get("/sante/").status_code, 200)


class LoggingTests(SimpleTestCase):
    def test_the_log_file_cannot_fill_the_disk(self):
        handler = settings.LOGGING["handlers"]["file"]

        self.assertEqual(handler["class"], "logging.handlers.RotatingFileHandler")
        self.assertLessEqual(handler["maxBytes"] * (handler["backupCount"] + 1), 20 * 1024 * 1024)


class BackupTests(TransactionTestCase):
    """Sans transaction ouverte autour du test : c'est la situation de la commande, lancée seule."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="convergefood-sauvegarde-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def archives(self):
        return sorted(self.folder.glob("convergefood-sauvegarde-*.zip"))

    @skipUnless(ON_SQLITE, "copie SQLite ; PostgreSQL est essayé par outils/essai_postgresql.py")
    def test_backup_holds_a_readable_copy_of_the_database_and_of_the_uploaded_files(self):
        get_user_model().objects.create_user("sauvegarde.essai", password="Essai-2027-xyz")
        document = Path(settings.MEDIA_ROOT) / "documents" / "essai-sauvegarde.txt"
        document.parent.mkdir(parents=True, exist_ok=True)
        document.write_text("statuts", encoding="utf-8")
        self.addCleanup(document.unlink)

        call_command("sauvegarder", dossier=str(self.folder), verbosity=0)

        (archive,) = self.archives()
        with zipfile.ZipFile(archive) as content:
            names = content.namelist()
            self.assertIn("base.sqlite3", names)
            self.assertIn("media/documents/essai-sauvegarde.txt", names)
            self.assertIn("LISEZ-MOI.txt", names)
            self.assertFalse([name for name in names if ".env" in name])
            content.extract("base.sqlite3", self.folder)
        copy = sqlite3.connect(self.folder / "base.sqlite3")
        self.addCleanup(copy.close)
        found = copy.execute("SELECT count(*) FROM auth_user WHERE username = 'sauvegarde.essai'").fetchone()[0]
        self.assertEqual(found, 1)

    @skipUnless(ON_SQLITE, "copie SQLite")
    def test_only_the_most_recent_backups_are_kept_and_other_files_are_left_alone(self):
        for stamp in ("20270101-020000", "20270102-020000", "20270103-020000"):
            (self.folder / f"convergefood-sauvegarde-{stamp}.zip").write_bytes(b"ancienne")
        other = self.folder / "notes.txt"
        other.write_text("à garder", encoding="utf-8")

        call_command("sauvegarder", dossier=str(self.folder), garder=2, verbosity=0)

        names = [path.name for path in self.archives()]
        self.assertEqual(len(names), 2)
        self.assertIn("convergefood-sauvegarde-20270103-020000.zip", names)
        self.assertTrue(other.exists())

    @skipUnless(ON_SQLITE, "copie SQLite")
    def test_a_backup_that_fails_leaves_no_archive_behind(self):
        with mock.patch("core.backup.add_media", side_effect=OSError("disque plein")):
            with self.assertRaises(CommandError):
                call_command("sauvegarder", dossier=str(self.folder), verbosity=0)

        self.assertEqual(list(self.folder.iterdir()), [])

    @skipUnless(ON_SQLITE, "copie SQLite")
    def test_media_can_be_left_out(self):
        call_command("sauvegarder", dossier=str(self.folder), sans_medias=True, verbosity=0)

        with zipfile.ZipFile(self.archives()[0]) as content:
            self.assertFalse([name for name in content.namelist() if name.startswith("media/")])


class SqliteCopyTests(SimpleTestCase):
    def test_the_copy_is_made_while_the_application_keeps_writing(self):
        """La base reste ouverte en écriture par l'application : la copie contient ce qui est enregistré,
        pas ce qui est en cours, et elle est saine."""
        with tempfile.TemporaryDirectory(prefix="convergefood-copie-") as name:
            source_path, target_path = Path(name) / "source.sqlite3", Path(name) / "copie.sqlite3"
            application = sqlite3.connect(source_path, isolation_level=None)
            application.execute("PRAGMA journal_mode=WAL")
            application.execute("CREATE TABLE visites (texte TEXT)")
            application.execute("INSERT INTO visites VALUES ('enregistrée')")
            application.execute("BEGIN IMMEDIATE")
            application.execute("INSERT INTO visites VALUES ('en cours')")
            reader = sqlite3.connect(source_path)

            backup.copy_sqlite(reader, target_path)

            reader.close()
            application.execute("ROLLBACK")
            application.close()
            copy = sqlite3.connect(target_path)
            rows = [row[0] for row in copy.execute("SELECT texte FROM visites")]
            copy.close()
        self.assertEqual(rows, ["enregistrée"])

    def test_a_database_that_stays_busy_stops_the_backup_instead_of_waiting_for_ever(self):
        with tempfile.TemporaryDirectory(prefix="convergefood-copie-") as name:
            source = sqlite3.connect(Path(name) / "source.sqlite3", isolation_level=None)
            source.execute("CREATE TABLE visites (texte TEXT)")
            source.execute("BEGIN IMMEDIATE")  # une écriture en cours sur la connexion même qui doit copier
            source.execute("INSERT INTO visites VALUES ('en cours')")
            try:
                with self.assertRaises(backup.BackupError):
                    backup.copy_sqlite(source, Path(name) / "copie.sqlite3", wait_seconds=0.3)
            finally:
                source.execute("ROLLBACK")
                source.close()

    def test_a_damaged_copy_is_refused(self):
        with tempfile.TemporaryDirectory(prefix="convergefood-copie-") as name:
            damaged = Path(name) / "copie.sqlite3"
            damaged.write_bytes(b"ceci n'est pas une base")

            with self.assertRaises(backup.BackupError):
                backup.check_sqlite(damaged)


class PostgresDumpTests(SimpleTestCase):
    DATABASE = {"ENGINE": "django.db.backends.postgresql", "NAME": "convergefood", "USER": "compte",
                "PASSWORD": "tres-secret", "HOST": "serveur.exemple", "PORT": "5432"}

    def test_the_password_is_given_by_the_environment_never_on_the_command_line(self):
        command, environment = backup.pg_dump_command(self.DATABASE, Path("base.dump"), "pg_dump")

        self.assertNotIn("tres-secret", " ".join(command))
        self.assertEqual(environment["PGPASSWORD"], "tres-secret")
        self.assertEqual(command[0], "pg_dump")
        self.assertIn("--format=custom", command)
        self.assertEqual(command[-1], "convergefood")

    def test_a_missing_pg_dump_is_said_clearly(self):
        with mock.patch("core.backup.shutil.which", return_value=None), mock.patch.dict("os.environ", {"PG_DUMP": ""}):
            with self.assertRaises(backup.BackupError) as raised:
                backup.find_pg_dump()

        self.assertIn("pg_dump", str(raised.exception))
