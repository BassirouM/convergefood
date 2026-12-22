"""Le catalogue anglais suit le code : chaque texte marqué pour la traduction a sa traduction, avec les mêmes
variables, et le catalogue compilé que lit le site est à jour. Sans cela, une page anglaise montrerait du français.

Le contrôle est celui de `python outils/traductions.py --verifier` ; il demande polib (requirements-dev.txt).
"""
import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from unittest import skipUnless

from django.conf import settings
from django.test import SimpleTestCase

TOOL = Path(settings.BASE_DIR) / "outils" / "traductions.py"
HAS_POLIB = importlib.util.find_spec("polib") is not None


def translation_tool():
    spec = importlib.util.spec_from_file_location("outil_traductions", TOOL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # les dataclasses du script retrouvent leur module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


@skipUnless(HAS_POLIB, "polib (requirements-dev.txt) n'est pas installé")
class EnglishCatalogTests(SimpleTestCase):
    def test_every_marked_text_has_an_up_to_date_english_translation(self):
        tool = translation_tool()
        report = io.StringIO()

        with redirect_stdout(report):
            code = tool.main(["--verifier"])

        self.assertEqual(code, 0, report.getvalue())
        self.assertIn(" 0 sans traduction.", report.getvalue())

    def test_no_template_leaves_a_text_out_of_translation(self):
        tool = translation_tool()

        left_out = {str(path.relative_to(tool.BASE_DIR)): found for path in tool.source_files(".html")
                    if (found := tool.untranslated_text(path.read_text(encoding="utf-8")))}

        self.assertEqual(left_out, {})
