"""`python manage.py enregistrer_cle_kobo` : la clé d'API du compte Kobo de test est rangée sans jamais être affichée."""
import os
import secrets
import stat
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock, skipUnless

import requests
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

MODULE = "kobo.management.commands.enregistrer_cle_kobo"


class TrialKeyTests(SimpleTestCase):
    def setUp(self):
        self.key = secrets.token_hex(20)  # 40 caractères, la forme d'une clé Kobo ; créée pour ce test
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "kobo-essai.env"
        self.get = mock.Mock(return_value=mock.Mock(status_code=200))

    def run_command(self, typed: str) -> str:
        out = StringIO()
        with mock.patch(f"{MODULE}.getpass", return_value=typed), mock.patch(f"{MODULE}.requests.get", self.get):
            call_command("enregistrer_cle_kobo", fichier=str(self.file), stdout=out)
        return out.getvalue()

    def saved(self) -> str:
        return self.file.read_text(encoding="utf-8")

    def test_an_accepted_key_is_saved_with_the_settings_of_a_real_server(self):
        self.run_command(self.key)

        for line in (f"KOBO_TOKEN={self.key}", "KOBO_MODE=live", "KOBO_API=kobotoolbox",
                     "KOBO_URL=https://kf.kobotoolbox.org"):
            self.assertIn(line + "\n", self.saved())

    def test_the_key_is_never_printed(self):
        shown = self.run_command(self.key)

        self.assertNotIn(self.key, shown)
        self.assertIn("Clé acceptée par Kobo", shown)

    def test_the_key_is_checked_with_the_server_before_it_is_saved(self):
        self.run_command(f"  Token {self.key}\n")

        (url,), options = self.get.call_args
        self.assertEqual(url, "https://kf.kobotoolbox.org/api/v2/assets/")
        self.assertEqual(options["headers"]["Authorization"], f"Token {self.key}")

    def test_a_text_that_is_not_a_key_is_refused_before_anything_is_sent_or_written(self):
        with self.assertRaises(CommandError) as raised:
            self.run_command("un-mot-de-passe-colle-par-erreur")

        self.assertIn("40 caractères", str(raised.exception))
        self.assertNotIn("un-mot-de-passe", str(raised.exception))
        self.get.assert_not_called()
        self.assertFalse(self.file.exists())

    def test_a_key_refused_by_kobo_is_not_saved(self):
        self.get.return_value = mock.Mock(status_code=401)

        with self.assertRaises(CommandError) as raised:
            self.run_command(self.key)

        self.assertIn("Clé refusée par Kobo", str(raised.exception))
        self.assertFalse(self.file.exists())

    def test_when_kobo_does_not_answer_the_key_is_kept_and_the_check_is_left_for_later(self):
        self.get.side_effect = requests.ConnectionError("réseau coupé")

        shown = self.run_command(self.key)

        self.assertIn(f"KOBO_TOKEN={self.key}\n", self.saved())
        self.assertIn("Kobo ne répond pas", shown)
        self.assertNotIn("Clé acceptée", shown)

    def test_a_new_key_replaces_the_old_one_and_keeps_the_form_identifiers(self):
        self.file.write_text("KOBO_TOKEN=ancienne\nKOBO_ASSET_UID=aXyGardee\n", encoding="utf-8")

        self.run_command(self.key)

        self.assertEqual(self.saved().count("KOBO_TOKEN="), 1)
        self.assertIn("KOBO_ASSET_UID=aXyGardee\n", self.saved())

    @skipUnless(os.name == "posix", "les droits de fichier de cette forme n'existent que sous Linux et macOS")
    def test_only_the_owner_can_read_the_file_even_when_it_already_existed_with_wider_rights(self):
        self.file.write_text("KOBO_ASSET_UID=aXyGardee\n", encoding="utf-8")
        os.chmod(self.file, 0o644)

        self.run_command(self.key)

        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
