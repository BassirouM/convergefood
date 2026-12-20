"""deploy/pythonanywhere.py, les deux modes du site gratuit : la démonstration et la production. Passer de l'une à
l'autre met les données de côté sans rien effacer ; une mise à jour reste dans le mode en place."""
import os
import tempfile
from pathlib import Path
from unittest import mock, skipUnless

from django.test import SimpleTestCase

from convergefood import settings as project_settings
from core.tests.test_pythonanywhere import DOMAIN, FakeSite, PythonAnywhereCase, env_values, load

ADDRESS = "coordination@exemple.org"
PRODUCTION = ("--production", ADDRESS)
# En dernier dans les deux modes : les fichiers statiques, puis l'archive du code source de la page « À propos ».
LAST = ["collectstatic", "preparer_archive"]


class ModeCase(PythonAnywhereCase):
    def demonstration(self, **options) -> FakeSite:
        """Un site installé en démonstration, avec une base et un fichier envoyé."""
        site = self.site(**options)
        self.assertEqual(site.install(), 0, site.text)
        (site.project / "instance" / "media").mkdir(parents=True)
        (site.project / "instance" / "db.sqlite3").write_text("base de démonstration", encoding="utf-8")
        (site.project / "instance" / "media" / "preuve.jpg").write_text("photo", encoding="utf-8")
        site.events.clear()
        site.shown.clear()
        return site

    def production(self, **options) -> FakeSite:
        site = self.demonstration(**options)
        self.assertEqual(site.install(argv=PRODUCTION), 0, site.text)
        (site.project / "instance").mkdir(exist_ok=True)
        (site.project / "instance" / "db.sqlite3").write_text("base de production", encoding="utf-8")
        site.events.clear()
        site.shown.clear()
        return site

    def manage_commands(self, site: FakeSite) -> list[str]:
        return [command[command.index("manage.py") + 1] for command in site.commands if "manage.py" in command]


class OpeningProductionTests(ModeCase):
    def test_the_demonstration_is_set_aside_and_nothing_is_erased(self):
        site = self.demonstration()

        self.assertEqual(site.install(argv=PRODUCTION), 0, site.text)

        aside = site.project / "instance-demonstration"
        self.assertEqual((aside / "db.sqlite3").read_text(encoding="utf-8"), "base de démonstration")
        self.assertEqual((aside / "media" / "preuve.jpg").read_text(encoding="utf-8"), "photo")
        self.assertFalse((site.project / "instance" / "db.sqlite3").exists())

    def test_the_settings_leave_the_demonstration_mode_and_keep_everything_else(self):
        site = self.demonstration()
        before = env_values(site.project / ".env")

        site.install(argv=PRODUCTION)

        after = env_values(site.project / ".env")
        self.assertEqual(after["DEMO_MODE"], "0")
        self.assertEqual({key: value for key, value in after.items() if key != "DEMO_MODE"},
                         {key: value for key, value in before.items() if key != "DEMO_MODE"})
        self.assertEqual(list(after), list(before))

    @skipUnless(os.name == "posix", "droits Unix seulement")
    def test_the_settings_file_stays_readable_by_the_account_only(self):
        site = self.demonstration()

        site.install(argv=PRODUCTION)

        self.assertEqual((site.project / ".env").stat().st_mode & 0o777, 0o600)

    def test_the_new_base_gets_no_demonstration_data(self):
        site = self.demonstration()

        site.install(argv=PRODUCTION)

        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", "ouvrir_production", *LAST])

    def test_the_first_super_administrator_gets_a_code_in_a_file_that_is_never_shown(self):
        site = self.demonstration()

        site.install(argv=("--production", "Coordination@Exemple.org"))

        opening = next(command for command in site.commands if "ouvrir_production" in command)
        code_file = site.home / "premier-acces-convergefood.txt"
        self.assertEqual(opening[opening.index("ouvrir_production") + 1:],
                         ["--identifiant", ADDRESS, "--fichier-code", str(code_file)])
        self.assertIn(f"cat {code_file}", site.text)
        self.assertIn("Entrer un code", site.text)

    def test_the_data_is_moved_before_the_new_base_is_made_and_the_site_reloaded_after(self):
        site = self.demonstration()

        site.install(argv=PRODUCTION)

        self.assertLess(site.position("manage.py", "migrate"), site.position("ouvrir_production"))
        self.assertLess(site.position("ouvrir_production"), site.position("reload"))
        self.assertIn(("page", f"https://{DOMAIN}/sante/"), site.events)

    def test_it_ends_by_saying_how_to_come_back_to_the_demonstration(self):
        site = self.demonstration()

        site.install(argv=PRODUCTION)

        self.assertIn("en production", site.text)
        self.assertIn("Passage en production : les données de la démonstration sont gardées dans "
                      "instance-demonstration, rien n'est effacé.", site.text)
        self.assertIn("--demonstration", site.text)
        self.assertIn("verifier_production", site.text)
        self.assertNotIn("DEMO_PASSWORD", site.text)

    def test_without_an_address_nothing_is_changed(self):
        site = self.demonstration()

        self.assertEqual(site.install(argv=("--production",)), 1)

        self.assertIn("adresse de courriel", site.text)
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "1")
        self.assertTrue((site.project / "instance" / "db.sqlite3").exists())
        self.assertEqual(site.commands, [])

    def test_what_is_not_an_address_is_refused_before_anything_is_done(self):
        for typed in ("coordination", "699112233", "a@b", "deux mots@exemple.org", "--identifiant"):
            with self.subTest(typed):
                site = self.demonstration(name=f"site-{abs(hash(typed))}")

                self.assertEqual(site.install(argv=("--production", typed)), 1)

                self.assertIn("adresse de courriel", site.text)
                self.assertEqual(site.commands, [])
                self.assertTrue((site.project / "instance" / "db.sqlite3").exists())

    def test_an_unknown_option_is_refused_with_the_three_ways_to_call_the_script(self):
        site = self.demonstration()

        self.assertEqual(site.install(argv=("--prod",)), 1)

        for word in ("--production", "--demonstration", "sans option"):
            self.assertIn(word, site.text)
        self.assertEqual(site.commands, [])

    def test_a_folder_already_set_aside_is_never_overwritten(self):
        site = self.demonstration()
        (site.project / "instance-demonstration").mkdir()
        (site.project / "instance-demonstration" / "db.sqlite3").write_text("ancienne copie", encoding="utf-8")

        self.assertEqual(site.install(argv=PRODUCTION), 1)

        self.assertIn("instance-demonstration", site.text)
        self.assertEqual((site.project / "instance-demonstration" / "db.sqlite3").read_text(encoding="utf-8"),
                         "ancienne copie")
        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de démonstration")
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "1")
        self.assertFalse([command for command in site.commands if "manage.py" in command])

    def test_a_failed_step_before_the_switch_leaves_the_demonstration_in_place(self):
        site = self.demonstration()
        site.failing = "pip"

        self.assertEqual(site.install(argv=PRODUCTION), 1)

        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "1")
        self.assertTrue((site.project / "instance" / "db.sqlite3").exists())
        self.assertFalse((site.project / "instance-demonstration").exists())


class NewSiteInProductionTests(ModeCase):
    """Un compte neuf ouvre directement en production : la démonstration vit alors sur un autre site."""

    def test_a_new_site_opens_in_production_without_any_demonstration_data(self):
        site = self.site()

        self.assertEqual(site.install(argv=PRODUCTION), 0, site.text)

        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "0")
        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", "ouvrir_production", *LAST])

    def test_the_first_super_administrator_of_a_new_site_gets_a_code_in_a_file(self):
        site = self.site()

        site.install(argv=PRODUCTION)

        command = next(command for command in site.commands if "ouvrir_production" in command)
        self.assertEqual(command[command.index("--identifiant") + 1], ADDRESS)
        self.assertEqual(command[command.index("--fichier-code") + 1],
                         str(site.home / "premier-acces-convergefood.txt"))

    def test_nothing_is_set_aside_and_the_script_does_not_say_so(self):
        site = self.site()

        site.install(argv=PRODUCTION)

        self.assertFalse((site.project / "instance-demonstration").exists())
        self.assertIn("Site ouvert directement en production : aucune donnée de démonstration n'est chargée.",
                      site.text)
        self.assertNotIn("instance-demonstration", site.text)
        self.assertNotIn("--demonstration", site.text)
        self.assertIn("verifier_production", site.text)
        self.assertNotIn("DEMO_PASSWORD", site.text)

    def test_an_update_of_such_a_site_stays_in_production_and_names_no_demonstration(self):
        site = self.site()
        site.install(argv=PRODUCTION)
        site.events.clear()
        site.shown.clear()

        self.assertEqual(site.install(), 0, site.text)

        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", *LAST])
        self.assertNotIn("instance-demonstration", site.text)
        self.assertNotIn("--demonstration", site.text)

    def test_a_site_that_keeps_a_demonstration_aside_still_says_how_to_come_back_to_it(self):
        site = self.production()

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn("instance-demonstration", site.text)
        self.assertIn("--demonstration", site.text)


class ProductionUpdateTests(ModeCase):
    def test_an_update_in_production_never_loads_the_demonstration(self):
        site = self.production()

        self.assertEqual(site.install(), 0, site.text)

        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", *LAST])
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "0")
        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de production")

    def test_an_update_in_production_does_not_talk_about_the_demonstration_password(self):
        site = self.production()

        site.install()

        self.assertIn("en production", site.text)
        self.assertNotIn("DEMO_PASSWORD", site.text)
        self.assertNotIn("Comptes de démonstration", site.text)

    def test_asking_for_production_again_changes_no_data(self):
        site = self.production()

        self.assertEqual(site.install(argv=("--production",)), 0, site.text)

        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", *LAST])
        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de production")
        self.assertTrue((site.project / "instance-demonstration" / "db.sqlite3").exists())

    def test_the_same_command_with_the_address_gives_a_new_code(self):
        site = self.production()

        self.assertEqual(site.install(argv=PRODUCTION), 0, site.text)

        self.assertIn("ouvrir_production", self.manage_commands(site))
        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de production")

    def test_the_option_survives_the_restart_that_follows_new_code(self):
        site = self.demonstration()
        (site.project / ".git").mkdir()
        site.heads = ["aaa", "bbb"]

        self.assertEqual(site.install(argv=PRODUCTION), 0, site.text)

        self.assertEqual(site.restart_arguments, list(PRODUCTION))
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "1")


class BackToTheDemonstrationTests(ModeCase):
    def test_production_is_set_aside_and_the_demonstration_comes_back_as_it_was(self):
        site = self.production()

        self.assertEqual(site.install(argv=("--demonstration",)), 0, site.text)

        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de démonstration")
        self.assertEqual((site.project / "instance" / "media" / "preuve.jpg").read_text(encoding="utf-8"), "photo")
        self.assertEqual((site.project / "instance-production" / "db.sqlite3").read_text(encoding="utf-8"),
                         "base de production")
        self.assertFalse((site.project / "instance-demonstration").exists())
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "1")
        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", "demo_setup", *LAST])

    def test_production_then_comes_back_with_its_data_and_needs_no_address(self):
        site = self.production()
        site.install(argv=("--demonstration",))
        site.events.clear()

        self.assertEqual(site.install(argv=("--production",)), 0, site.text)

        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de production")
        self.assertEqual((site.project / "instance-demonstration" / "db.sqlite3").read_text(encoding="utf-8"),
                         "base de démonstration")
        self.assertEqual(env_values(site.project / ".env")["DEMO_MODE"], "0")
        self.assertNotIn("ouvrir_production", self.manage_commands(site))

    def test_asking_for_the_demonstration_while_in_it_is_a_plain_update(self):
        site = self.demonstration()

        self.assertEqual(site.install(argv=("--demonstration",)), 0, site.text)

        self.assertEqual((site.project / "instance" / "db.sqlite3").read_text(encoding="utf-8"), "base de démonstration")
        self.assertFalse((site.project / "instance-production").exists())
        self.assertEqual(self.manage_commands(site), ["migrate", "charger_referentiels", "demo_setup", *LAST])


class CurrentModeTests(SimpleTestCase):
    """Le script lit le mode comme le projet lit DEMO_MODE. Sinon il prendrait une démonstration pour la production :
    plus de données de démonstration à la mise à jour, et un passage en production jugé déjà fait."""

    VALUES = ("1", "0", "true", "True", "oui", "OUI", "yes", "on", "false", "non", "off", " 1 ", "", None)

    def script_mode(self, value) -> str:
        with tempfile.TemporaryDirectory() as folder:
            env_file = Path(folder) / ".env"
            env_file.write_text("SECRET_KEY=x\n" + ("" if value is None else f"DEMO_MODE={value}\n"), encoding="utf-8")
            return load().current_mode(env_file)

    def project_mode(self, value) -> str:
        script = load()
        environ = {key: kept for key, kept in os.environ.items() if key != "DEMO_MODE"}
        if value is not None:
            environ["DEMO_MODE"] = value
        with mock.patch.dict(os.environ, environ, clear=True):
            return script.DEMONSTRATION if project_settings.env_bool("DEMO_MODE", True) else script.PRODUCTION

    def test_the_script_and_the_project_read_the_same_mode_from_every_value(self):
        for value in self.VALUES:
            with self.subTest(value=value):
                self.assertEqual(self.script_mode(value), self.project_mode(value))

    def test_both_modes_are_met_among_these_values(self):
        self.assertEqual({self.project_mode(value) for value in self.VALUES}, {"demonstration", "production"})

    def test_a_site_without_a_settings_file_yet_is_a_demonstration(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(load().current_mode(Path(folder) / ".env"), "demonstration")
