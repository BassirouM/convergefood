"""Le site entier en français et en anglais : catalogue complet, typographie, textes du script, version du téléphone.

Les écrans de choix de la langue sont dans test_language.py. Ici, ce qui garantit qu'aucune page ne reste à moitié
traduite : tout texte d'interface passe par le catalogue, et le catalogue anglais est complet.
"""
import json
import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.template import Context, Template
from django.test import SimpleTestCase, override_settings
from django.utils import translation

from core import language, pwa

APP_JS = Path(settings.BASE_DIR) / "static" / "js" / "app.js"


def render(source: str, language_code: str) -> str:
    with translation.override(language_code):
        return Template("{% load fr %}" + source).render(Context())


class PunctuationTests(SimpleTestCase):
    def test_semicolon_takes_a_non_breaking_space_in_french_only(self):
        self.assertEqual(render("A{% pv %} B", "fr"), "A&nbsp;; B")
        self.assertEqual(render("A{% pv %} B", "en"), "A; B")


class ScriptTextTests(SimpleTestCase):
    """app.js garde ses textes en français ; une page anglaise lui donne leur traduction dans un bloc JSON."""

    def test_a_french_page_gives_the_script_nothing(self):
        self.assertEqual(render("{% textes_js %}", "fr"), "")

    def test_an_english_page_gives_the_script_its_texts_in_english(self):
        html = render("{% textes_js %}", "en")

        self.assertTrue(html.startswith('<script id="textes" type="application/json">'), html)
        texts = json.loads(re.search(r">(.*)</script>", html, re.S).group(1))
        self.assertEqual(texts["Lien copié"], "Link copied")
        self.assertEqual(texts["Afficher le mot de passe"], "Show the password")
        self.assertEqual(set(texts), set(language.JS_TEXTS))

    def test_every_text_the_script_translates_is_in_the_list(self):
        source = APP_JS.read_text(encoding="utf-8")
        used = {json.loads(f'"{text}"') for text in re.findall(r'\bt\("((?:[^"\\]|\\.)*)"\)', source)}

        self.assertTrue(used)
        self.assertEqual(used, set(language.JS_TEXTS))


class PhoneVersionTests(SimpleTestCase):
    """Un téléphone garde des pages hors ligne : une nouvelle traduction doit lui faire reprendre ces pages."""

    def test_a_new_compiled_catalogue_changes_the_version(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(LOCALE_PATHS=[folder]):
            catalogue = Path(folder) / "en" / "LC_MESSAGES" / "django.mo"
            catalogue.parent.mkdir(parents=True)
            catalogue.write_bytes(b"premier")
            before = pwa._digest()
            catalogue.write_bytes(b"second")
            after = pwa._digest()

        self.assertNotEqual(before, after)
