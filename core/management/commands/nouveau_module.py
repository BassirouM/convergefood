"""Crée un module prêt à brancher : une application Django avec sa déclaration, sa page, son entrée de menu et ses tests.

    python manage.py nouveau_module formations
    python manage.py nouveau_module recensement "Recensement des membres" --description "Membres, femmes et jeunes."

Pour un module de la feuille de route (`core/roadmap.py`), le nom, la description et l'icône viennent de celle-ci.
"""
from __future__ import annotations

import importlib.util
import json
import keyword
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import URLResolver, get_resolver
from django.utils import translation
from django.utils.html import escape

from core import modules

NAME = re.compile(r"[a-z][a-z0-9_]{1,29}")
MAX_LABEL = 60
MENU_ORDER = 85  # après « Mises à jour », avant « Formulaire Kobo » et « Synchronisation »
DEFAULT_ICON = "plans"
DEFAULT_SUMMARY = "Module en préparation."


def taken_prefixes() -> set[str]:
    """Les premiers mots des adresses de la plateforme : « stocks » pour /stocks/…, « media » pour /media/…"""
    found = set()

    def walk(resolver, prefix: str = "") -> None:
        for entry in resolver.url_patterns:
            route = prefix + str(entry.pattern)
            if isinstance(entry, URLResolver):
                walk(entry, route)
            else:
                found.add(route.split("/")[0].lstrip("^"))

    walk(get_resolver())
    return {segment for segment in found if segment and not segment.startswith("<")}


def literal(text: str) -> str:
    """Une chaîne Python sûre, quels que soient les guillemets et les accents du texte."""
    return json.dumps(str(text), ensure_ascii=False)


FILES = {
    "__init__.py": "",
    "apps.py": '''from django.apps import AppConfig


class {camel}Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "{key}"
    verbose_name = {label_literal}
''',
    "module.py": '''"""Le module {label_quoted} : ce qu'il apporte à la plateforme. Guide : docs/MODULES.md.

Pour aller plus loin : un formulaire Kobo (`forms`), des alertes (`alert_types` et le point d'extension « alerts »),
ses chiffres sur l'accueil (« home_summary »), un onglet sur la fiche des coopératives (`record_tabs`).
Modèle complet : stock/module.py. `python manage.py check` vérifie chaque chemin écrit ici.
"""
from core.modules import ModuleSpec, NavEntry

MODULE = ModuleSpec(
    "{key}", {label_literal},
    {summary_literal},
    "{icon}", setting="{key}", order={order}, urls="{key}.urls", audience={audience_literal},
    nav=(NavEntry("{key}", {label_literal}, "{icon}", "{key}:accueil", order={menu_order},
                  allowed="core.permissions.can_view_modules"),),
)
''',
    "urls.py": '''from django.urls import path

from {key} import views

app_name = "{key}"

urlpatterns = [
    path("{slug}/", views.home, name="accueil"),
]
''',
    "views.py": '''"""Les pages du module {label_quoted}."""
from django.shortcuts import render

from core import permissions as perms
from {key}.module import MODULE


@perms.requires_module("{key}")
@perms.allowed(perms.can_view_modules)  # coordination, agences et partenaires ; à adapter dans core/permissions.py
def home(request):
    return render(request, "{key}/accueil.html", {{"module": MODULE}})
''',
    "migrations/__init__.py": "",
    "templates/{key}/accueil.html": '''{{% extends "base.html" %}}
{{% block title %}}{{{{ module.label }}}}{{% endblock %}}
{{% block content %}}
<div class="page-head">
  <div>
    <h1>{{{{ module.label }}}}</h1>
    <p class="sub">{{{{ module.summary }}}}</p>
  </div>
</div>
{{# Les pages du module se construisent ici : voir docs/MODULES.md. #}}
<section class="card"><div class="empty"><p>Ce module est en préparation&nbsp;: ses pages arrivent bientôt.</p></div></section>
{{% endblock %}}
''',
    "tests/__init__.py": "",
    "tests/test_{key}.py": '''"""Tests du module {label_quoted} : sa page s'ouvre depuis le menu et disparaît quand le module est coupé."""
from django.test import TestCase, override_settings

from core import permissions as perms
from kobo.tests.test_kobo import make_user


class {camel}PageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = make_user("suivi.{key}", perms.SUIVI)

    def test_its_page_opens_from_the_menu(self):
        self.client.force_login(self.staff)

        page = self.client.get("/{slug}/")

        self.assertContains(page, {heading_literal})
        self.assertContains(page, 'href="/{slug}/"')

    @override_settings(MODULES=("registre",))
    def test_switched_off_its_page_is_not_found(self):
        self.client.force_login(self.staff)

        self.assertEqual(self.client.get("/{slug}/").status_code, 404)
''',
}


class Command(BaseCommand):
    help = "Crée un module prêt à brancher : application, déclaration, page, entrée de menu et tests."

    def add_arguments(self, parser):
        parser.add_argument("cle", help="Nom court du module : lettres minuscules, chiffres et « _ » (ex. formations).")
        parser.add_argument("nom", nargs="?", default="", help="Nom affiché (ex. « Formations »).")
        parser.add_argument("--description", default="", help="Ce que le module apporte, en une phrase.")
        parser.add_argument("--dossier", default=str(settings.BASE_DIR), help="Dossier où créer l'application.")

    def handle(self, *args, **options):
        key, planned = options["cle"], self._planned(options["cle"])
        with translation.override("fr"):  # le code du module s'écrit en français, la langue source
            label = (options["nom"] or (planned.label if planned else "")).strip()
            self._check(key, label, Path(options["dossier"]))
            values = self._values(key, label, options["description"], planned)
        target = Path(options["dossier"]) / key
        for name, content in FILES.items():
            path = target / name.format(key=key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content.format(**values), encoding="utf-8")
        self.stdout.write(f"Module {values['label_quoted']} créé dans {target}.\nÉtapes suivantes :\n"
                          f"  1. Ajoutez \"{key}\" à INSTALLED_APPS, dans convergefood/settings.py.\n"
                          f"  2. python manage.py check   (vérifie le branchement du module)\n"
                          f"  3. python manage.py test {key}\n"
                          f"  4. Décrivez ce que le module apporte dans {key}/module.py : guide dans docs/MODULES.md.")
        if not modules.setting_enabled(key):
            self.stdout.write(f"  5. Le réglage MODULES du fichier .env ne le nomme pas : ajoutez « {key} », "
                              f"ou écrivez MODULES={modules.ALL}.")

    @staticmethod
    def _planned(key: str):
        return next((module for module in modules.planned_modules() if module.key == key), None)

    @staticmethod
    def _check(key: str, label: str, folder: Path) -> None:
        if not NAME.fullmatch(key):
            raise CommandError(f"Le nom « {key} » ne convient pas : de 2 à 30 lettres minuscules sans accent, chiffres "
                               "et « _ », en commençant par une lettre.")
        if keyword.iskeyword(key):
            raise CommandError(f"« {key} » est un mot réservé de Python : choisissez-en un autre.")
        taken = next((module for module in modules.installed_modules() if key in (module.key, module.setting)), None)
        if taken is not None:
            raise CommandError(f"« {key} » est déjà la clé du module « {taken.label} ».")
        if importlib.util.find_spec(key) is not None:
            raise CommandError(f"« {key} » est déjà le nom d'un module Python : choisissez-en un autre.")
        if (folder / key).exists():
            raise CommandError(f"Le dossier {folder / key} existe déjà.")
        if not label:
            raise CommandError(f"Donnez le nom du module, par exemple : python manage.py nouveau_module {key} \"Mon module\".")
        if len(label) > MAX_LABEL or "\n" in label:
            raise CommandError(f"Le nom du module tient sur une ligne de {MAX_LABEL} caractères au plus.")
        slug = key.replace("_", "-")
        if slug in taken_prefixes():
            raise CommandError(f"L'adresse /{slug}/ est déjà prise par la plateforme : choisissez un autre nom.")

    @staticmethod
    def _values(key: str, label: str, description: str, planned) -> dict:
        orders = [module.order for module in modules.listed_modules()]
        return {
            "key": key, "slug": key.replace("_", "-"), "camel": "".join(part.capitalize() for part in key.split("_")),
            "label_literal": literal(label), "label_quoted": f"« {label} »",
            "summary_literal": literal(description.strip() or (planned.summary if planned else DEFAULT_SUMMARY)),
            "audience_literal": literal(planned.audience if planned else ""),
            "icon": planned.icon if planned else DEFAULT_ICON,
            "order": max(orders, default=0) + 10, "menu_order": MENU_ORDER,
            "heading_literal": literal(f"<h1>{escape(label)}</h1>"),
        }
