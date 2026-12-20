"""outils/publier.py : le dossier du dépôt public est l'image exacte de la liste publiée, et rien de secret n'y part."""
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from core.source import source_files
from outils.publier import copy_files, findings

# Écrits en morceaux : ce fichier est publié, et le contrôle ne doit pas s'arrêter sur ses propres exemples.
PRIVATE_KEY = "-----BEGIN OPENSSH " + "PRIVATE KEY-----"
ACCESS_TOKEN = "ghp" + "_" + "a1B2" * 9
HOME_FOLDER = "C:" + "\\Users\\" + "quelquun\\projet"
REAL_ADDRESS = "prenom.nom" + "@" + "organisation.org"


class CopyTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name) / "source"
        self.target = Path(folder.name) / "cible"
        for name, content in (("manage.py", "code"), ("docs/guide.md", "guide"), ("secret.txt", "à garder ici")):
            (self.source / name).parent.mkdir(parents=True, exist_ok=True)
            (self.source / name).write_text(content, encoding="utf-8")
        self.target.mkdir()

    def files(self) -> list[str]:
        return sorted(path.relative_to(self.target).as_posix() for path in self.target.rglob("*") if path.is_file())

    def test_only_the_listed_files_are_copied(self):
        written, removed = copy_files(["manage.py", "docs/guide.md"], self.source, self.target)

        self.assertEqual((written, removed), (2, 0))
        self.assertEqual(self.files(), ["docs/guide.md", "manage.py"])
        self.assertEqual((self.target / "docs" / "guide.md").read_text(encoding="utf-8"), "guide")

    def test_a_second_copy_writes_nothing(self):
        copy_files(["manage.py", "docs/guide.md"], self.source, self.target)

        self.assertEqual(copy_files(["manage.py", "docs/guide.md"], self.source, self.target), (0, 0))

    def test_a_changed_file_is_written_again(self):
        copy_files(["manage.py"], self.source, self.target)
        (self.source / "manage.py").write_text("code corrigé", encoding="utf-8")

        self.assertEqual(copy_files(["manage.py"], self.source, self.target), (1, 0))
        self.assertEqual((self.target / "manage.py").read_text(encoding="utf-8"), "code corrigé")

    def test_a_file_no_longer_published_is_removed_with_its_empty_folder(self):
        copy_files(["manage.py", "docs/guide.md"], self.source, self.target)

        self.assertEqual(copy_files(["manage.py"], self.source, self.target), (0, 1))
        self.assertEqual(self.files(), ["manage.py"])
        self.assertFalse((self.target / "docs").exists())

    def test_the_history_of_the_public_repository_is_never_touched(self):
        (self.target / ".git" / "objects").mkdir(parents=True)
        (self.target / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="ascii")

        copy_files(["manage.py"], self.source, self.target)

        self.assertEqual(self.files(), [".git/HEAD", "manage.py"])
        self.assertTrue((self.target / ".git" / "objects").is_dir())


class FindingsTests(SimpleTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def check(self, name: str, content: str) -> list[str]:
        (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(content, encoding="utf-8")
        return findings([name], self.folder)

    def test_secrets_and_personal_data_are_reported_with_their_line(self):
        cases = ((PRIVATE_KEY, "clé privée"), (f"TOKEN = '{ACCESS_TOKEN}'", "jeton d'accès"),
                 (f"chemin = r'{HOME_FOLDER}'", "dossier personnel"), (f"Contact : {REAL_ADDRESS}", "adresse de courriel"))
        for content, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(self.check("outils/essai.py", f"# première ligne\n{content}\n"),
                                 [f"outils/essai.py:2 : {reason}"])

    def test_example_addresses_are_accepted(self):
        lines = ["coop.esp@example.org", "adresse-d-envoi@exemple.org", "noreply@convergefood.test",
                 "postgres://convergefood:MOT_DE_PASSE@127.0.0.1:5432/convergefood"]

        self.assertEqual(self.check("docs/comptes.md", "\n".join(lines)), [])

    def test_an_example_address_stays_one_when_typed_with_capitals(self):
        lines = ["Coordination@Exemple.ORG", "Suivi@Example.Org", "NoReply@convergefood.test"]

        self.assertEqual(self.check("core/tests/test_essai.py", "\n".join(lines)), [])

    def test_a_real_address_typed_with_capitals_is_still_stopped(self):
        self.assertEqual(self.check("docs/contact.md", REAL_ADDRESS.upper()), ["docs/contact.md:1 : adresse de courriel"])

    def test_licence_texts_of_fonts_and_icons_keep_their_authors(self):
        self.assertEqual(self.check("static/icons/LICENSE-icones.txt", f"Copyright {REAL_ADDRESS}"), [])
        self.assertEqual(self.check("static/fonts/OFL.txt", f"Copyright {REAL_ADDRESS}"), [])

    def test_a_settings_file_is_refused_but_not_its_template(self):
        self.assertEqual(self.check("deploy/.env", "SECRET_KEY=abc\n"), ["deploy/.env : fichier de réglages"])
        self.assertEqual(self.check(".env.exemple", "SECRET_KEY=\n"), [])

    def test_pictures_are_not_read_as_text(self):
        (self.folder / "logo.png").write_bytes(b"\x89PNG" + PRIVATE_KEY.encode("ascii"))

        self.assertEqual(findings(["logo.png"], self.folder), [])

    def test_the_project_has_nothing_to_withdraw_before_publication(self):
        self.assertEqual(findings(source_files(), Path(settings.BASE_DIR)), [])
