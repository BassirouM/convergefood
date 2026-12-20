"""outils/essayer_kobo_reel.py : l'essai sur un vrai Kobo en un double-clic. Les trois commandes s'enchaînent avec
la clé rangée par ENREGISTRER_CLE_KOBO.bat ; la clé n'est jamais affichée. Ici, les commandes sont fausses : rien
ne sort de l'ordinateur."""
import importlib.util
import secrets
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
TOOL = BASE / "outils" / "essayer_kobo_reel.py"
STEPS = ["installer_formulaires_kobo", "tester_kobo", "essayer_kobo"]
INSTALLED = ("Serveur : https://kf.kobotoolbox.org\nOK     Suivi des engagements : créé et déployé (aSuivi1).\n"
             "À copier dans .env :\nKOBO_ASSET_UID=aSuivi1\nKOBO_ASSET_UID_STOCK=aStock2\nKOBO_ASSET_UID_PRIX=aPrix3\n"
             "KOBO_ASSET_UID_SBCC=aSbcc4\n")


def load():
    spec = importlib.util.spec_from_file_location("essayer_kobo_reel", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeCommands:
    """Les trois commandes, en faux : chacune note ce qu'elle a reçu et répond ce qu'on lui a dit de répondre."""

    def __init__(self, answers=None):
        self.answers = {"installer_formulaires_kobo": (0, INSTALLED), **(answers or {})}
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, name: str, environ: dict) -> tuple[int, str]:
        self.calls.append((name, dict(environ)))
        return self.answers.get(name, (0, f"{name} : tout va bien"))

    @property
    def names(self) -> list[str]:
        return [name for name, _environ in self.calls]


class RealTrialToolTests(SimpleTestCase):
    def setUp(self):
        self.tool = load()
        self.key = secrets.token_hex(20)  # la forme d'une clé Kobo ; créée pour ce test
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.key_file = Path(folder.name) / "kobo-essai.env"
        self.report = Path(folder.name) / "essai_kobo.txt"
        self.shown: list[str] = []

    def store_key(self, *more: str) -> None:
        lines = ["KOBO_MODE=live", "KOBO_API=kobotoolbox", "KOBO_URL=https://kf.kobotoolbox.org",
                 f"KOBO_TOKEN={self.key}", *more]
        self.key_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def run_tool(self, commands: FakeCommands) -> int:
        return self.tool.main(run=commands, key_file=self.key_file, report=self.report, out=self.shown.append,
                              environ={"PATH": "chemin"})

    @property
    def text(self) -> str:
        return "\n".join(self.shown)

    def test_without_the_key_it_says_which_file_to_double_click_and_runs_nothing(self):
        commands = FakeCommands()

        self.assertEqual(self.run_tool(commands), 1)

        self.assertIn("ENREGISTRER_CLE_KOBO.bat", self.text)
        self.assertEqual(commands.calls, [])

    def test_the_three_steps_run_in_order_on_the_real_server_with_the_stored_key(self):
        self.store_key()
        commands = FakeCommands()

        self.assertEqual(self.run_tool(commands), 0, self.text)

        self.assertEqual(commands.names, STEPS)
        for _name, environ in commands.calls:
            self.assertEqual((environ["KOBO_MODE"], environ["KOBO_URL"], environ["KOBO_TOKEN"]),
                             ("live", "https://kf.kobotoolbox.org", self.key))
            self.assertEqual(environ["PATH"], "chemin")

    def test_the_forms_made_at_the_first_step_are_used_by_the_next_ones_and_kept_beside_the_key(self):
        self.store_key()
        commands = FakeCommands()

        self.run_tool(commands)

        expected = {"KOBO_ASSET_UID": "aSuivi1", "KOBO_ASSET_UID_STOCK": "aStock2", "KOBO_ASSET_UID_PRIX": "aPrix3",
                    "KOBO_ASSET_UID_SBCC": "aSbcc4"}
        for _name, environ in commands.calls[1:]:
            self.assertEqual({name: environ.get(name) for name in expected}, expected)
        kept = dict(line.split("=", 1) for line in self.key_file.read_text(encoding="utf-8").splitlines())
        self.assertEqual({name: kept.get(name) for name in expected}, expected)
        self.assertEqual(kept["KOBO_TOKEN"], self.key)

    def test_forms_found_at_an_earlier_trial_are_given_to_the_first_step(self):
        self.store_key("KOBO_ASSET_UID=aDejaLa")
        commands = FakeCommands()

        self.run_tool(commands)

        self.assertEqual(commands.calls[0][1]["KOBO_ASSET_UID"], "aDejaLa")

    def test_the_other_lines_of_the_key_file_are_kept_as_they_are(self):
        self.store_key("# réglages du site", "SECRET_KEY=valeur=avec=des=signes", "PUBLIC_URL=https://exemple.org")
        before = self.key_file.read_text(encoding="utf-8").splitlines()

        self.run_tool(FakeCommands())

        after = self.key_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(after[:len(before)], before)
        self.assertEqual(after[len(before):], ["KOBO_ASSET_UID=aSuivi1", "KOBO_ASSET_UID_STOCK=aStock2",
                                               "KOBO_ASSET_UID_PRIX=aPrix3", "KOBO_ASSET_UID_SBCC=aSbcc4"])

    def test_a_form_already_noted_is_replaced_in_place_when_kobo_gives_another_one(self):
        self.store_key("KOBO_ASSET_UID=aAncien", "PUBLIC_URL=https://exemple.org")

        self.run_tool(FakeCommands())

        lines = self.key_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[4:6], ["KOBO_ASSET_UID=aSuivi1", "PUBLIC_URL=https://exemple.org"])
        self.assertEqual(sum(line.startswith("KOBO_ASSET_UID=") for line in lines), 1)

    def test_the_settings_file_of_a_site_can_be_given_instead(self):
        self.assertEqual(self.tool.key_file_from(["--fichier", "reglages.env"]), Path("reglages.env"))
        self.assertEqual(self.tool.key_file_from([]), self.tool.KEY_FILE)
        with self.assertRaises(SystemExit):
            self.tool.key_file_from(["--autre"])

    def test_a_step_that_fails_stops_the_trial_and_says_which_one(self):
        self.store_key()
        commands = FakeCommands({"tester_kobo": (1, "ÉCHEC  Stocks : Kobo refuse la clé.")})

        self.assertEqual(self.run_tool(commands), 1)

        self.assertEqual(commands.names, STEPS[:2])
        self.assertIn("Kobo refuse la clé", self.text)
        self.assertIn("étape 2", self.text)
        self.assertNotIn("ESSAI RÉUSSI", self.text)

    def test_success_is_said_plainly(self):
        self.store_key()

        self.run_tool(FakeCommands())

        self.assertIn("ESSAI RÉUSSI", self.text)

    def test_the_key_is_never_shown_nor_written_in_the_report_even_if_a_command_prints_it(self):
        self.store_key()
        commands = FakeCommands({"tester_kobo": (0, f"Authorization: Token {self.key}")})

        self.run_tool(commands)

        report = self.report.read_text(encoding="utf-8")
        self.assertNotIn(self.key, self.text)
        self.assertNotIn(self.key, report)
        self.assertIn("clé masquée", report)

    def test_the_report_keeps_what_each_step_said(self):
        self.store_key()

        self.run_tool(FakeCommands())

        report = self.report.read_text(encoding="utf-8")
        for words in ("installer_formulaires_kobo", "aSuivi1", "tester_kobo : tout va bien", "essayer_kobo : tout va bien"):
            self.assertIn(words, report)

    def test_a_key_file_that_is_not_for_a_real_server_is_refused(self):
        self.key_file.write_text("KOBO_MODE=mock\nKOBO_TOKEN=\n", encoding="utf-8")
        commands = FakeCommands()

        self.assertEqual(self.run_tool(commands), 1)

        self.assertEqual(commands.calls, [])
        self.assertIn("ENREGISTRER_CLE_KOBO.bat", self.text)

    def test_the_double_click_file_is_plain_windows_text_and_runs_the_tool_from_the_project(self):
        raw = (BASE / "ESSAYER_KOBO.bat").read_bytes()

        raw.decode("ascii")
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertIn(rb'".venv\Scripts\python.exe" outils\essayer_kobo_reel.py', raw)
