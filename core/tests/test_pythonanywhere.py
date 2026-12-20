"""deploy/pythonanywhere.py : mise en ligne gratuite de la démonstration sur PythonAnywhere. Essayé ici avec de
fausses commandes et une fausse API : rien n'est installé et aucune requête ne sort."""
import ast
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

from kobo.mock_api import DEFAULT_MOCK_TOKEN

BASE = Path(settings.BASE_DIR)
SCRIPT = BASE / "deploy" / "pythonanywhere.py"
GUIDE = BASE / "docs" / "DEPLOIEMENT_GRATUIT.md"
DOMAIN = "compte.pythonanywhere.com"
HEALTHY = (200, json.dumps({"etat": "ok", "base": "ok"}))
READABLE_PASSWORD = re.compile(r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}")


def load():
    spec = importlib.util.spec_from_file_location("pythonanywhere_deploy", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def env_values(path: Path) -> dict[str, str]:
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if "=" in line and not line.startswith("#")]
    return dict(line.split("=", 1) for line in lines)


class FakeSite:
    """Un compte PythonAnywhere de théâtre : un dossier personnel, un projet cloné, de fausses commandes et une
    fausse API. Chaque commande et chaque appel sont notés dans `events`, dans l'ordre."""

    def __init__(self, folder: Path, module, webapps=(), failing="", api_refusal=None, health=HEALTHY):
        self.module = module
        self.home = folder / "home"
        self.project = self.home / "convergefood"
        self.wsgi_dir = folder / "var_www"
        for path in (self.project, self.wsgi_dir):
            path.mkdir(parents=True)
        (self.project / "manage.py").write_text("", encoding="utf-8")
        (self.project / "requirements.txt").write_text("Django\n", encoding="utf-8")
        self.webapps = [dict(app) for app in webapps]
        self.failing = failing
        self.api_refusal = api_refusal
        self.health = health
        self.events: list[tuple] = []
        self.shown: list[str] = []
        self.heads = ["aaa"]
        self.restarts = 0
        self.pauses: list[float] = []

    def run(self, command, cwd):
        command = [str(part) for part in command]
        self.events.append(("commande", command))
        if self.failing and self.failing in command:
            raise self.module.Stop(f"la commande {self.failing} a échoué")
        if command[1:3] == ["-m", "venv"] or command[0] == "virtualenv":
            python = self.module.venv_python(Path(command[-1]))
            python.parent.mkdir(parents=True, exist_ok=True)
            python.write_text("", encoding="utf-8")
        if "rev-parse" in command:
            return self.heads[0] if len(self.heads) == 1 else self.heads.pop(0)
        return ""

    def api(self, method, path, data=None):
        data = dict(data or {})
        self.events.append(("api", method, path, data))
        if self.api_refusal and (method, path) == self.api_refusal[:2]:
            return self.api_refusal[2], (self.api_refusal[3:] or ({"detail": "refus de théâtre"},))[0]
        if (method, path) == ("GET", "webapps/"):
            return 200, [dict(app) for app in self.webapps]
        if (method, path) == ("POST", "webapps/"):
            if not re.fullmatch(r"python3\d+", data.get("python_version", "")):
                return 400, {"python_version": [f'"{data.get("python_version")}" is not a valid choice.']}
            self.webapps.append({"domain_name": data["domain_name"]})
            return 201, {"domain_name": data["domain_name"]}
        if method == "PATCH" and not re.fullmatch(r"3\.\d+", data.get("python_version", "3.0")):
            return 400, {"python_version": [f'"{data["python_version"]}" is not a valid choice.']}
        return 200, {"status": "OK"}

    def fetch(self, url):
        self.events.append(("page", url))
        if isinstance(self.health, list):
            return self.health.pop(0) if len(self.health) > 1 else self.health[0]
        return self.health

    def restart(self, environ, argv=()):
        self.restarts += 1
        self.restart_arguments = list(argv)
        return 0

    def install(self, environ=None, api="fausse", argv=()):
        environ = {"USER": "Compte", "API_TOKEN": "jeton-de-theatre"} if environ is None else environ
        return self.module.main(
            environ, project=self.project, home=self.home, run=self.run, api=self.api if api == "fausse" else api,
            fetch=self.fetch, wsgi_dir=self.wsgi_dir, out=self.shown.append, restart=self.restart,
            pause=self.pauses.append, argv=list(argv))

    @property
    def commands(self) -> list[list[str]]:
        return [event[1] for event in self.events if event[0] == "commande"]

    @property
    def api_calls(self) -> list[tuple]:
        return [event[1:] for event in self.events if event[0] == "api"]

    def position(self, *words: str) -> int:
        """Rang de la première commande ou du premier appel qui contient tous ces mots."""
        for rank, event in enumerate(self.events):
            flat = " ".join(str(part) for part in (event[1] if event[0] == "commande" else event[1:]))
            if all(word in flat for word in words):
                return rank
        raise AssertionError(f"aucun événement avec {words} dans {self.events}")

    @property
    def text(self) -> str:
        return "\n".join(self.shown)


class PythonAnywhereCase(SimpleTestCase):
    def setUp(self):
        self.module = load()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def site(self, name="a", **options) -> FakeSite:
        return FakeSite(self.folder / name, self.module, **options)


class ScriptFileTests(SimpleTestCase):
    def setUp(self):
        self.raw = SCRIPT.read_bytes()
        self.tree = ast.parse(self.raw.decode("utf-8"))

    def test_it_only_needs_the_standard_library(self):
        imported = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                imported.add(node.module.split(".")[0])

        self.assertEqual(imported - set(sys.stdlib_module_names), set())

    def test_it_is_written_for_python_3_12_and_later(self):
        ast.parse(self.raw.decode("utf-8"), feature_version=(3, 12))

    def test_it_has_unix_line_endings_and_starts_with_python(self):
        self.assertNotIn(b"\r", self.raw)
        self.assertTrue(self.raw.startswith(b"#!/usr/bin/env python3\n"))


class AddressTests(PythonAnywhereCase):
    def test_the_address_follows_the_account_name(self):
        self.assertEqual(self.module.webapp_domain("Compte", {}), DOMAIN)

    def test_the_european_system_has_its_own_address_and_api(self):
        environ = {"PYTHONANYWHERE_DOMAIN": "eu.pythonanywhere.com", "PYTHONANYWHERE_SITE": "eu.pythonanywhere.com"}

        self.assertEqual(self.module.webapp_domain("compte", environ), "compte.eu.pythonanywhere.com")
        self.assertEqual(self.module.site_host(environ), "eu.pythonanywhere.com")
        self.assertEqual(self.module.site_host({}), "www.pythonanywhere.com")

    def test_the_european_api_is_found_from_the_domain_alone(self):
        self.assertEqual(self.module.site_host({"PYTHONANYWHERE_DOMAIN": "eu.pythonanywhere.com"}),
                         "eu.pythonanywhere.com")

    def test_the_account_name_comes_from_the_console_when_the_variable_is_missing(self):
        environ = self.module.console_environ({"API_TOKEN": "x"}, user=lambda: "compte")

        self.assertEqual(environ, {"API_TOKEN": "x", "USER": "compte"})

    def test_the_account_name_of_the_console_variable_is_kept(self):
        environ = self.module.console_environ({"USER": "autre"}, user=lambda: "compte")

        self.assertEqual(environ["USER"], "autre")

    def test_the_python_of_the_site_is_where_linux_puts_it(self):
        python = self.module.venv_python(Path("/srv/site/venv"), system="posix")

        self.assertEqual(python.as_posix(), "/srv/site/venv/bin/python")

    def test_old_python_is_refused_with_the_command_to_use(self):
        with self.assertRaisesMessage(self.module.Stop, "python3.13"):
            self.module.check_python((3, 10, 12))

        self.module.check_python((3, 12, 0))


class SettingsFileTests(PythonAnywhereCase):
    def test_first_install_writes_settings_with_secrets_of_its_own(self):
        site = self.site()

        self.assertEqual(site.install(), 0, site.text)

        values = env_values(site.project / ".env")
        self.assertEqual(values["DEMO_MODE"], "1")
        self.assertEqual(values["PUBLIC_URL"], f"https://{DOMAIN}")
        self.assertRegex(values["SECRET_KEY"], r"^[0-9a-f]{64}$")
        self.assertRegex(values["KOBO_MOCK_TOKEN"], r"^[0-9a-f]{48}$")
        self.assertNotEqual(values["KOBO_MOCK_TOKEN"], DEFAULT_MOCK_TOKEN)
        self.assertRegex(values["DEMO_PASSWORD"], READABLE_PASSWORD)

    def test_settings_ask_browsers_to_stay_in_https(self):
        site = self.site()
        site.install()

        self.assertEqual(env_values(site.project / ".env")["SECURE_HSTS_SECONDS"], "31536000")

    def test_two_sites_never_share_their_secrets(self):
        first, second = self.site("a"), self.site("b")
        first.install()
        second.install()

        one, two = env_values(first.project / ".env"), env_values(second.project / ".env")
        for key in ("SECRET_KEY", "DEMO_PASSWORD", "KOBO_MOCK_TOKEN"):
            with self.subTest(key=key):
                self.assertNotEqual(one[key], two[key])

    def test_an_update_keeps_the_settings_as_they_are(self):
        site = self.site()
        site.install()
        before = (site.project / ".env").read_bytes()

        self.assertEqual(site.install(), 0, site.text)

        self.assertEqual((site.project / ".env").read_bytes(), before)

    def test_secrets_are_never_shown_nor_passed_to_a_command(self):
        site = self.site()
        site.install()
        site.install()

        values = env_values(site.project / ".env")
        everything = site.text + repr(site.events)
        for key in ("SECRET_KEY", "DEMO_PASSWORD", "KOBO_MOCK_TOKEN"):
            with self.subTest(key=key):
                self.assertNotIn(values[key], everything)
        self.assertNotIn("jeton-de-theatre", everything)

    @skipUnless(os.name == "posix", "les droits de fichier Unix n'existent pas sous Windows")
    def test_settings_file_is_readable_by_the_account_only(self):
        site = self.site()
        site.install()

        self.assertEqual((site.project / ".env").stat().st_mode & 0o777, 0o600)


class InstallStepsTests(PythonAnywhereCase):
    def test_steps_run_in_order_with_the_python_of_the_site(self):
        site = self.site()

        self.assertEqual(site.install(), 0, site.text)

        python = str(self.module.venv_python(site.home / ".virtualenvs" / "convergefood"))
        order = [site.position("-m", "venv"), site.position("pip", "install", "requirements.txt"),
                 site.position("migrate"), site.position("charger_referentiels"),
                 site.position("demo_setup", "--si-vide"), site.position("collectstatic"),
                 site.position("preparer_archive"),
                 site.position("POST", f"webapps/{DOMAIN}/reload/"), site.position(f"https://{DOMAIN}/sante/")]
        self.assertEqual(order, sorted(order))
        for command in site.commands:
            if "manage.py" in command or "pip" in command:
                with self.subTest(command=command):
                    self.assertEqual(command[0], python)

    def test_libraries_are_installed_without_filling_the_small_disk(self):
        site = self.site()
        site.install()

        pip = next(command for command in site.commands if "pip" in command)
        self.assertIn("--no-cache-dir", pip)

    def test_without_the_venv_module_the_python_of_the_site_is_made_with_virtualenv(self):
        site = self.site(failing="venv")

        self.assertEqual(site.install(), 0, site.text)

        self.assertLess(site.position("virtualenv", "--python"), site.position("pip", "install"))

    def test_an_update_reuses_the_python_folder(self):
        site = self.site()
        site.install()
        site.events.clear()

        site.install()

        self.assertFalse([command for command in site.commands if "venv" in command or "virtualenv" in command])
        self.assertTrue([command for command in site.commands if "migrate" in command])

    def test_a_failed_step_stops_everything_before_the_site_is_touched(self):
        site = self.site(failing="migrate")

        self.assertEqual(site.install(), 1)

        self.assertIn("migrate", site.text)
        self.assertFalse([command for command in site.commands if "collectstatic" in command])
        self.assertEqual(site.api_calls, [])


class WebAppTests(PythonAnywhereCase):
    def test_the_web_app_is_created_then_pointed_at_the_project(self):
        site = self.site()
        site.install()

        version = f"python{sys.version_info.major}{sys.version_info.minor}"
        self.assertIn(("POST", "webapps/", {"domain_name": DOMAIN, "python_version": version}), site.api_calls)
        patch = next(call for call in site.api_calls if call[0] == "PATCH")
        self.assertEqual(patch[1], f"webapps/{DOMAIN}/")
        self.assertEqual(patch[2], {"source_directory": str(site.project),
                                    "virtualenv_path": str(site.home / ".virtualenvs" / "convergefood"),
                                    "force_https": "true"})

    def test_the_first_install_goes_through_with_an_api_as_strict_as_the_real_one(self):
        site = self.site()

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn("C'est en ligne", site.text)

    def test_an_existing_web_app_with_another_python_is_moved_to_the_python_of_the_site(self):
        site = self.site(webapps=[{"domain_name": DOMAIN, "python_version": "3.10"}])

        self.assertEqual(site.install(), 0, site.text)

        patch = next(call for call in site.api_calls if call[0] == "PATCH")
        self.assertEqual(patch[2]["python_version"], f"{sys.version_info.major}.{sys.version_info.minor}")

    def test_an_existing_web_app_with_the_right_python_is_not_asked_to_change_it(self):
        current = f"{sys.version_info.major}.{sys.version_info.minor}"
        site = self.site(webapps=[{"domain_name": DOMAIN, "python_version": current}])

        self.assertEqual(site.install(), 0, site.text)

        patch = next(call for call in site.api_calls if call[0] == "PATCH")
        self.assertNotIn("python_version", patch[2])

    def test_an_existing_web_app_is_reused(self):
        site = self.site(webapps=[{"domain_name": DOMAIN}])
        site.install()

        self.assertFalse([call for call in site.api_calls if call[:2] == ("POST", "webapps/")])
        self.assertTrue([call for call in site.api_calls if call[0] == "PATCH"])

    def test_the_start_file_of_the_site_loads_the_project(self):
        site = self.site()
        site.install()

        start = (site.wsgi_dir / "compte_pythonanywhere_com_wsgi.py").read_text(encoding="utf-8")
        compile(start, "wsgi.py", "exec")
        self.assertIn(repr(str(site.project)), start)
        self.assertIn("from convergefood.wsgi import application", start)

    def test_a_refusal_of_pythonanywhere_is_reported_and_nothing_is_reloaded(self):
        site = self.site(api_refusal=("POST", "webapps/", 403))

        self.assertEqual(site.install(), 1)

        self.assertIn("403", site.text)
        self.assertFalse([call for call in site.api_calls if call[1].endswith("reload/")])

    def test_a_slow_start_reported_by_the_reload_is_left_to_the_final_check(self):
        slow = ("POST", f"webapps/{DOMAIN}/reload/", 409, {"status": "error", "error": "slow_startup_error"})
        site = self.site(api_refusal=slow, health=[(502, ""), HEALTHY])

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn("C'est en ligne", site.text)
        self.assertIn("démarrage", site.text)

    def test_a_reload_that_is_refused_stops_the_install(self):
        for status, answer in ((409, {"error": "autre_erreur"}), (409, "texte"), (500, {"error": "slow_startup_error"})):
            with self.subTest(status=status, answer=answer):
                site = self.site(name=f"essai{status}{len(str(answer))}",
                                 api_refusal=("POST", f"webapps/{DOMAIN}/reload/", status, answer))

                self.assertEqual(site.install(), 1)

                self.assertNotIn("C'est en ligne", site.text)
                self.assertFalse([event for event in site.events if event[0] == "page"])

    def test_a_token_that_is_no_longer_valid_asks_for_a_new_console(self):
        site = self.site(api_refusal=("GET", "webapps/", 401))

        self.assertEqual(site.install(), 1)

        self.assertIn("nouvelle console", site.text)

    def test_the_api_token_is_never_sent_to_an_address_that_is_not_pythonanywhere(self):
        foreign = ({"PYTHONANYWHERE_SITE": "pythonanywhere.com.exemple.org"},
                   {"PYTHONANYWHERE_SITE": "fauxpythonanywhere.com"},
                   {"PYTHONANYWHERE_DOMAIN": "exemple.org"},
                   {"PYTHONANYWHERE_DOMAIN": "exemple.org", "PYTHONANYWHERE_SITE": "www.pythonanywhere.com"})
        for rank, variables in enumerate(foreign):
            with self.subTest(variables=variables):
                site = self.site(name=f"essai{rank}")

                code = site.install(environ={"USER": "compte", "API_TOKEN": "jeton-de-theatre", **variables})

                self.assertEqual(code, 1)
                self.assertIn("PythonAnywhere", site.text)
                self.assertEqual(site.events, [])
                self.assertFalse((site.project / ".env").exists())

    def test_an_unexpected_account_name_is_refused_before_anything_is_done(self):
        for rank, name in enumerate(("", "a/b", "compte.exemple.org", "a b")):
            with self.subTest(name=name):
                site = self.site(name=f"essai{rank}")

                self.assertEqual(site.install(environ={"USER": name, "API_TOKEN": "jeton-de-theatre"}), 1)

                self.assertEqual(site.events, [])
                self.assertFalse((site.project / ".env").exists())

    def test_without_the_api_token_it_says_where_to_create_it_and_changes_nothing(self):
        site = self.site()

        self.assertEqual(site.install(environ={"USER": "compte"}, api=None), 1)

        self.assertIn("API Token", site.text)
        self.assertEqual(site.events, [])
        self.assertFalse((site.project / ".env").exists())


class EndOfInstallTests(PythonAnywhereCase):
    def test_it_ends_with_the_address_and_where_to_read_the_password(self):
        site = self.site()

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn(f"https://{DOMAIN}", site.text)
        self.assertIn("grep DEMO_PASSWORD", site.text)
        self.assertIn("Run until", site.text)

    def test_a_site_that_does_not_answer_is_not_announced_as_online(self):
        site = self.site(health=(500, "erreur"))

        self.assertEqual(site.install(), 1)

        self.assertIn("error log", site.text)
        self.assertNotIn("C'est en ligne", site.text)
        self.assertEqual(len(site.pauses), self.module.HEALTH_ATTEMPTS - 1)

    def test_a_site_that_needs_a_moment_after_the_reload_is_waited_for(self):
        site = self.site(health=[(502, ""), (503, ""), HEALTHY])

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn("C'est en ligne", site.text)
        self.assertEqual(len(site.pauses), 2)

    def test_a_site_that_answers_at_once_is_not_made_to_wait(self):
        site = self.site()
        site.install()

        self.assertEqual(site.pauses, [])

    def test_the_default_page_of_a_new_web_app_can_go_on_answering_for_forty_seconds(self):
        """Vu sur un vrai compte le 19 décembre 2026 : après le rechargement, la page par défaut de PythonAnywhere
        a encore répondu 404 pendant 38 secondes avant que le site démarre."""
        site = self.site(health=[(404, "")] * 8 + [HEALTHY])

        self.assertEqual(site.install(), 0, site.text)

        self.assertIn("C'est en ligne", site.text)
        self.assertEqual(sum(site.pauses), 40)

    def test_a_site_that_never_answers_is_given_about_three_minutes(self):
        site = self.site(health=(404, ""))

        self.assertEqual(site.install(), 1)

        self.assertGreaterEqual(sum(site.pauses), 170)
        self.assertLessEqual(sum(site.pauses), 200)

    def test_the_last_step_says_that_a_wait_is_normal(self):
        site = self.site()
        site.install()

        self.assertIn("[6/6] Vérification (le site peut mettre jusqu'à trois minutes à redémarrer)", site.text)


class UpdateTests(PythonAnywhereCase):
    def clone(self, **options) -> FakeSite:
        site = self.site(**options)
        (site.project / ".git").mkdir()
        return site

    def test_an_update_fetches_the_new_code_before_anything_else(self):
        site = self.clone()

        self.assertEqual(site.install(), 0, site.text)

        self.assertLess(site.position("git", "pull", "--ff-only"), site.position("pip", "install"))
        self.assertEqual(site.restarts, 0)

    def test_new_code_restarts_the_script_so_that_the_new_version_does_the_install(self):
        site = self.clone()
        site.heads = ["aaa", "bbb"]

        self.assertEqual(site.install(), 0, site.text)

        self.assertEqual(site.restarts, 1)
        self.assertFalse([command for command in site.commands if "pip" in command])

    def test_the_restarted_script_does_not_restart_again(self):
        site = self.clone()
        site.heads = ["aaa", "bbb"]

        site.install(environ={"USER": "compte", "API_TOKEN": "jeton-de-theatre", self.module.RESTARTED: "1"})

        self.assertEqual(site.restarts, 0)
        self.assertTrue([command for command in site.commands if "pip" in command])


class GuideTests(SimpleTestCase):
    def test_the_free_hosting_guide_gives_the_two_commands(self):
        guide = GUIDE.read_text(encoding="utf-8")

        self.assertIn("git clone https://github.com/BassirouM/convergefood.git", guide)
        self.assertIn("python3.13 convergefood/deploy/pythonanywhere.py", guide)

    def test_the_guide_says_how_to_keep_a_site_for_training_and_another_for_production(self):
        guide = GUIDE.read_text(encoding="utf-8")

        self.assertIn("python3.13 convergefood/deploy/pythonanywhere.py --production coordination@exemple.org", guide)
        self.assertIn("eu.pythonanywhere.com", guide)
        self.assertIn("Deux sites", guide)

    def test_the_readme_points_to_the_free_hosting_guide(self):
        self.assertIn("docs/DEPLOIEMENT_GRATUIT.md", (BASE / "README.md").read_text(encoding="utf-8"))


class AutomaticCheckTests(SimpleTestCase):
    def test_the_tests_run_with_every_accepted_python_and_the_one_of_the_free_host(self):
        workflow = (BASE / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")

        self.assertIn('python: ["3.12", "3.13", "3.14"]', workflow)
        self.assertIn("python-version: ${{ matrix.python }}", workflow)

    def test_the_free_install_is_rehearsed_with_real_commands(self):
        workflow = (BASE / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")

        self.assertIn("python outils/essai_pythonanywhere.py", workflow)


class RealCommandTests(PythonAnywhereCase):
    def test_a_command_that_fails_stops_the_install_with_its_last_lines(self):
        command = [sys.executable, "-c", "import sys; print('debut'); sys.stderr.write('boum en fin'); sys.exit(3)"]

        with self.assertRaisesMessage(self.module.Stop, "boum en fin"):
            self.module.run_command(command, self.folder)

    def test_a_command_that_succeeds_gives_what_it_wrote(self):
        written = self.module.run_command([sys.executable, "-c", "print('abc')"], self.folder)

        self.assertEqual(written.strip(), "abc")
