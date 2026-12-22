"""`python manage.py nouveau_module` crée un module complet, que la plateforme branche seule une fois installé."""
import importlib
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path

from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.utils import translation

from convergefood.urls import root_patterns
from core import checks, modules
from core import permissions as perms
from core.navigation import user_context
from kobo.tests.test_kobo import make_user
from plans.models import Cooperative

KEY = "essai_neuf"
FILES = {"__init__.py", "apps.py", "module.py", "urls.py", "views.py", "migrations/__init__.py",
         f"templates/{KEY}/accueil.html", "tests/__init__.py", f"tests/test_{KEY}.py"}


def menu(user) -> dict:
    request = RequestFactory().get("/")
    request.user = user
    return {item.label: item.url for item in user_context(request)["NAV"]}


class GeneratedModule:
    """Un module créé dans un dossier temporaire, puis installé comme le fait l'équipe informatique."""

    def setUp(self):
        super().setUp()
        directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def create(self, *args, **options) -> str:
        out = io.StringIO()
        call_command("nouveau_module", *args, dossier=str(self.folder), stdout=out, **options)
        return out.getvalue()

    def install(self, key: str = KEY) -> None:
        """Comme l'équipe informatique : le dossier sur le chemin de Python, l'application dans INSTALLED_APPS."""
        sys.path.insert(0, str(self.folder))
        importlib.invalidate_caches()

        def forget():
            sys.path.remove(str(self.folder))
            for name in [name for name in sys.modules if name.split(".")[0] in (key, f"{key}_adresses")]:
                del sys.modules[name]
            modules._discover.cache_clear()

        self.addCleanup(forget)
        installed = self.settings(INSTALLED_APPS=[*settings.INSTALLED_APPS, key], MODULES=(modules.ALL,))
        installed.enable()
        self.addCleanup(installed.disable)
        urlconf = types.ModuleType(f"{key}_adresses")
        urlconf.urlpatterns = root_patterns()
        sys.modules[urlconf.__name__] = urlconf
        addresses = self.settings(ROOT_URLCONF=urlconf.__name__)
        addresses.enable()
        self.addCleanup(addresses.disable)


class NewModuleTests(GeneratedModule, TestCase):
    @classmethod
    def setUpTestData(cls):
        from kobo.tests.test_kobo import load_plans

        load_plans()
        cls.staff = make_user("suivi.neuf", perms.SUIVI)
        cls.coop = make_user("coop.neuf", perms.COOPERATIVE, cooperative=Cooperative.objects.get(code="ESP"))

    def test_it_writes_a_complete_application_and_says_what_to_do_next(self):
        said = self.create(KEY, "Essai neuf")

        written = {path.relative_to(self.folder / KEY).as_posix() for path in (self.folder / KEY).rglob("*") if path.is_file()}
        self.assertEqual(written, FILES)
        for step in ("INSTALLED_APPS", "python manage.py check", f"python manage.py test {KEY}", "docs/MODULES.md"):
            self.assertIn(step, said)

    def test_once_installed_its_page_opens_from_the_menu_and_passes_the_check(self):
        self.create(KEY, "Essai neuf")
        self.install()
        self.client.force_login(self.staff)

        page = self.client.get("/essai-neuf/")

        self.assertContains(page, "<h1>Essai neuf</h1>")
        self.assertEqual(menu(self.staff)["Essai neuf"], "/essai-neuf/")
        self.assertIn(KEY, [module.key for module in modules.listed_modules()])
        self.assertEqual(checks.module_wiring(None), [])

    def test_switched_off_its_page_is_not_found_and_its_entry_leaves_the_menu(self):
        self.create(KEY, "Essai neuf")
        self.install()
        self.client.force_login(self.staff)

        with self.settings(MODULES=("registre",)):
            status = self.client.get("/essai-neuf/").status_code
            entries = menu(self.staff)

        self.assertEqual(status, 404)
        self.assertNotIn("Essai neuf", entries)

    def test_a_cooperative_account_cannot_open_it(self):
        self.create(KEY, "Essai neuf")
        self.install()
        self.client.force_login(self.coop)

        self.assertEqual(self.client.get("/essai-neuf/").status_code, 403)
        self.assertNotIn("Essai neuf", menu(self.coop))

    def test_when_the_modules_setting_does_not_name_it_the_command_says_so(self):
        with self.settings(MODULES=("registre", "stocks")):
            said = self.create(KEY, "Essai neuf")

        self.assertIn(f"ajoutez « {KEY} »", said)
        self.assertNotIn("ajoutez « ", self.create("essai_deux", "Essai deux"))

    def test_a_planned_module_takes_its_description_from_the_roadmap_and_leaves_it(self):
        self.create("formations")
        self.install("formations")

        created = modules.get_module("formations")

        self.assertEqual((created.label, created.icon, created.status), ("Formations", "utilisateur", modules.ACTIVE))
        self.assertIn("attestations", created.summary)
        self.assertNotIn("formations", [module.key for module in modules.planned_modules()])

    def test_a_planned_module_is_written_in_french_even_from_an_english_session(self):
        with translation.override("en"):
            self.create("formations")

        written = (self.folder / "formations" / "module.py").read_text(encoding="utf-8")

        self.assertIn('"Formations"', written)
        self.assertIn("attestations", written)

    def test_a_name_with_quotes_and_accents_is_written_safely(self):
        self.create(KEY, 'Récoltes « bis » d\'essai "x"')
        self.install()
        self.client.force_login(self.staff)

        self.assertEqual(modules.get_module(KEY).label, 'Récoltes « bis » d\'essai "x"')
        self.assertEqual(self.client.get("/essai-neuf/").status_code, 200)

    def test_names_that_do_not_fit_are_refused_and_nothing_is_written(self):
        (self.folder / "deja_la").mkdir()
        for args, message in (
            (("Essai-Neuf", "Essai"), "« Essai-Neuf » ne convient pas"),
            (("json", "Essai"), "« json » est déjà le nom d'un module Python"),
            (("stock", "Essai"), "« stock » est déjà le nom d'un module Python"),
            (("class", "Essai"), "« class » est un mot réservé de Python"),
            (("stocks", "Essai"), "« stocks » est déjà la clé du module « Stocks des magasins »"),
            (("deja_la", "Essai"), "existe déjà"),
            ((KEY,), "Donnez le nom du module"),
            ((KEY, "  "), "Donnez le nom du module"),
            ((KEY, "x" * 61), "60 caractères au plus"),
            (("media", "Essai"), "L'adresse /media/ est déjà prise"),
        ):
            with self.subTest(args=args):
                with self.assertRaisesMessage(CommandError, message):
                    self.create(*args)
        self.assertEqual([path.name for path in self.folder.iterdir()], ["deja_la"])


class ItsOwnTestsTests(GeneratedModule, SimpleTestCase):
    """Les tests écrits par la commande passent, lancés comme `manage.py test` les lance.

    Ils tournent hors de toute transaction d'un autre test : à la fin de leur classe, Django ferme la connexion
    à la base. Sur PostgreSQL, cela couperait une transaction ouverte autour ; SQLite en mémoire ignore cette
    fermeture. D'où une classe sans transaction (SimpleTestCase) qui a accès à la base.
    """

    databases = {"default"}

    def run_its_own_tests(self) -> tuple:
        self.assertFalse(connection.in_atomic_block, "les tests du module tournent dans la transaction d'un autre test")
        suite = unittest.defaultTestLoader.loadTestsFromName(f"{KEY}.tests.test_{KEY}")
        result = unittest.TestResult()
        suite.run(result)
        return result.testsRun, result.failures, result.errors

    def test_its_own_tests_pass(self):
        self.create(KEY, "Essai neuf")
        self.install()

        self.assertEqual(self.run_its_own_tests(), (2, [], []))

    def test_they_also_pass_with_quotes_and_accents_in_the_name(self):
        self.create(KEY, 'Récoltes « bis » d\'essai "x"')
        self.install()

        self.assertEqual(self.run_its_own_tests(), (2, [], []))
