"""La base se choisit par une adresse (PostgreSQL en production, SQLite sinon)."""
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test import SimpleTestCase, TestCase

from convergefood.database import database_settings

SQLITE_FILE = Path("instance") / "db.sqlite3"


class DatabaseSettingsTests(SimpleTestCase):
    def test_without_an_address_the_database_is_the_local_sqlite_file(self):
        config = database_settings("", SQLITE_FILE)

        self.assertEqual(config["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(config["NAME"], SQLITE_FILE)

    def test_sqlite_keeps_its_journal_beside_the_file_and_writers_wait_their_turn(self):
        """Pas de mode WAL : il exige que tous les accès viennent de la même machine. Chez un hébergeur, la console et
        le site tournent sur deux machines qui partagent un disque réseau : le mode WAL y donne « disk I/O error »."""
        options = database_settings("", SQLITE_FILE)["OPTIONS"]

        self.assertIn("journal_mode=DELETE", options["init_command"])
        self.assertNotIn("WAL", options["init_command"])
        self.assertEqual(options["transaction_mode"], "IMMEDIATE")
        self.assertGreaterEqual(options["timeout"], 20)

    def test_a_postgres_address_is_read_part_by_part(self):
        config = database_settings("postgres://suivi:mot%40de%2Fpasse@base.exemple.org:6543/convergefood", SQLITE_FILE)

        self.assertEqual(config["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual((config["NAME"], config["USER"], config["PASSWORD"]), ("convergefood", "suivi", "mot@de/passe"))
        self.assertEqual((config["HOST"], config["PORT"]), ("base.exemple.org", "6543"))

    def test_postgres_connections_are_kept_and_checked_before_use(self):
        config = database_settings("postgresql://suivi:secret@localhost/convergefood?sslmode=require", SQLITE_FILE)

        self.assertEqual(config["PORT"], "")
        self.assertGreater(config["CONN_MAX_AGE"], 0)
        self.assertTrue(config["CONN_HEALTH_CHECKS"])
        self.assertEqual(config["OPTIONS"], {"sslmode": "require"})

    def test_a_local_postgres_can_be_reached_through_its_socket_folder(self):
        config = database_settings("postgres://suivi@/convergefood?host=/var/run/postgresql", SQLITE_FILE)

        self.assertEqual((config["NAME"], config["USER"], config["HOST"]), ("convergefood", "suivi", ""))
        self.assertEqual(config["OPTIONS"], {"host": "/var/run/postgresql"})

    def test_another_kind_of_address_is_refused_without_showing_the_password(self):
        with self.assertRaises(ImproperlyConfigured) as raised:
            database_settings("mysql://suivi:tres-secret@localhost/convergefood", SQLITE_FILE)

        self.assertIn("DATABASE_URL", str(raised.exception))
        self.assertNotIn("tres-secret", str(raised.exception))

    def test_an_address_without_database_name_or_with_a_bad_port_is_refused(self):
        for url in ("postgres://suivi:tres-secret@localhost/", "postgres://suivi:tres-secret@localhost:cinq/base",
                    "postgres:///base"):
            with self.subTest(url=url), self.assertRaises(ImproperlyConfigured) as raised:
                database_settings(url, SQLITE_FILE)
            self.assertNotIn("tres-secret", str(raised.exception))


class RunningDatabaseTests(TestCase):
    def test_the_application_uses_the_settings_built_from_the_address(self):
        from django.conf import settings

        self.assertEqual(settings.DATABASES["default"]["ENGINE"], connection.settings_dict["ENGINE"])
        if connection.vendor == "sqlite":
            self.assertEqual(connection.settings_dict["OPTIONS"]["transaction_mode"], "IMMEDIATE")
