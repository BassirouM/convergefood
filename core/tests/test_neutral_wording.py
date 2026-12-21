"""Le site ne met aucune agence en avant et ne s'annonce pas comme une démonstration.

L'équipe qui vérifie et valide s'écrit « la coordination ». Le nom d'une agence ne reste que là où il désigne
l'agence elle-même : la liste des organisations, l'auteur d'un contenu, le destinataire d'une livraison."""
import ast
import re
from pathlib import Path

import docx
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from core.models import ORGANIZATIONS
from core.source import _kept

BASE = Path(settings.BASE_DIR)
APPS = ("core", "plans", "registry", "sbcc", "kobo", "stock", "prices", "alerts", "digest", "convergence")
AGENCY_ITSELF = {"PAM", "du PAM", "Livraison aux cantines scolaires (PAM)"}
# Le numéro vert des plaintes et suggestions est celui du PAM : la page nomme l'agence elle-même.
AGENCY_ITSELF_PAGES = {"templates/core/_numero_vert.html"}
# Pages d'outils où le mot reste exact : contenu de l'archive, comptes de test, lien temporaire de l'ordinateur.
TOOL_PAGES = {"templates/core/a_propos.html", "templates/core/comptes_demo.html", "templates/core/partager.html"}


def templates():
    for path in sorted((BASE / "templates").rglob("*.html")):
        yield path.relative_to(BASE).as_posix(), path.read_text(encoding="utf-8")


def interface_texts():
    """Les textes du code, sans les commentaires, les docstrings, les tests ni les migrations."""
    for app in APPS:
        for path in sorted((BASE / app).rglob("*.py")):
            if {"tests", "migrations"} & set(path.parts):
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                          if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                          and node.body and isinstance(node.body[0], ast.Expr)
                          and isinstance(node.body[0].value, ast.Constant)}
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
                    yield path.relative_to(BASE).as_posix(), node.lineno, node.value


class NoAgencyInFrontTests(SimpleTestCase):
    def test_no_page_template_names_pam(self):
        self.assertEqual([name for name, text in templates() if "PAM" in text and name not in AGENCY_ITSELF_PAGES], [])
        hotline = (BASE / "templates/core/_numero_vert.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"[^ ]* ?PAM", hotline), ["du PAM"])  # seulement le propriétaire du numéro

    def test_the_code_names_pam_only_as_an_agency_among_the_others(self):
        named = [f"{path}:{line}: {text[:60]}" for path, line, text in interface_texts()
                 if "PAM" in text and text not in AGENCY_ITSELF]
        self.assertEqual(named, [])

    def test_organisations_are_listed_in_alphabetical_order_without_a_rank(self):
        codes = [code for code, _label in ORGANIZATIONS]

        self.assertEqual(codes, sorted(codes))
        self.assertEqual(dict(ORGANIZATIONS)["PAM"], "PAM")


# Dans un guide publié, le PAM est nommé parmi les autres organisations, à son rang dans l'ordre alphabétique, ou
# comme l'organisation à qui appartient MoDa. Jamais comme celle qui valide, héberge ou dirige.
AMONG_THE_OTHERS = re.compile(r"ONUDI, PAM, UNCDF|MoDa du PAM|MoDa \(PAM")


def published_guides():
    """Le fichier README, les guides de docs/ qui partent sur GitHub, et le schéma d'architecture."""
    guides = [BASE / "README.md", *sorted((BASE / "docs").glob("*.md")), BASE / "docs" / "architecture.html"]
    return [path for path in guides if _kept(path.relative_to(BASE).as_posix())]


def architecture_file_lines() -> list[str]:
    document = docx.Document(str(BASE / "docs" / "ARCHITECTURE.docx"))
    cells = [cell.text for table in document.tables for row in table.rows for cell in row.cells]
    return [paragraph.text for paragraph in document.paragraphs] + cells


class NoAgencyInFrontOfTheGuidesTests(SimpleTestCase):
    def named(self, label: str, lines) -> list[str]:
        return [f"{label}:{number}: {line.strip()[:70]}" for number, line in enumerate(lines, start=1)
                if "PAM" in AMONG_THE_OTHERS.sub("", line)]

    def test_published_guides_name_pam_only_among_the_others_or_as_the_owner_of_moda(self):
        named = []
        for path in published_guides():
            named += self.named(path.name, path.read_text(encoding="utf-8").splitlines())

        self.assertEqual(named, [])

    def test_the_architecture_file_names_pam_only_among_the_others_or_as_the_owner_of_moda(self):
        self.assertEqual(self.named("ARCHITECTURE.docx", architecture_file_lines()), [])


class NoDemonstrationNoticeTests(TestCase):
    def test_pages_carry_no_demonstration_banner(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin.sobre"))

        for url in ("/", "/a-propos/", "/prix/"):
            html = self.client.get(url, follow=True).content.decode()
            for gone in ("demo-banner", "données fictives", "Date simulée", "fictifs de démonstration"):
                self.assertNotIn(gone, html, url)

    def test_the_sign_in_page_carries_no_demonstration_banner(self):
        html = self.client.get("/connexion/").content.decode()

        self.assertNotIn("demo-banner", html)
        self.assertNotIn("Date simulée", html)

    def test_no_data_page_calls_its_data_fictitious_or_a_demonstration(self):
        named = [name for name, text in templates() if name not in TOOL_PAGES
                 and any(word in text for word in ("fictif", "fictive", "de démonstration", "(démo)"))]
        # Seule exception : l'accès rapide de la page de connexion, qui n'existe que sur l'ordinateur de présentation.
        self.assertEqual(named, ["templates/core/connexion.html"])

    def test_no_account_name_or_label_says_demo(self):
        named = [f"{path}:{line}" for path, line, text in interface_texts() if "(démo)" in text]
        self.assertEqual(named, [])


class AccountNamesMigrationTests(TestCase):
    """Les comptes déjà en base (site en ligne) perdent « (démo) » à la mise à jour, sans rechargement des données."""

    def test_the_migration_drops_the_demo_suffix_and_the_agency_put_in_front(self):
        from importlib import import_module

        from django.apps import apps

        from core.models import UserProfile

        names = {"essai.admin": "PAM, super administrateur (démo)", "essai.coop": "Coopérative Espoir (démo)",
                 "essai.main": "Compte créé à la main"}
        for username, name in names.items():
            user = get_user_model().objects.create_user(username)
            UserProfile.objects.update_or_create(user=user, defaults={"role": "lecteur", "display_name": name})

        import_module("core.migrations.0011_noms_sans_demo").drop_demo_suffix(apps, None)

        shown = dict(UserProfile.objects.filter(user__username__in=names).values_list("user__username", "display_name"))
        self.assertEqual(shown, {"essai.admin": "Super administrateur", "essai.coop": "Coopérative Espoir",
                                 "essai.main": "Compte créé à la main"})
