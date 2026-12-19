"""Documents générés depuis la base (comptes de test, guide de démonstration, crédits des photos)."""
import json
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings
from docx import Document

from core.demo import run_demo_setup
from outils.generer_documents import WARNING, accounts_docx, accounts_markdown, demo_accounts, guide_docx

EXPECTED = json.loads((Path(settings.BASE_DIR) / "demo" / "attendus_demo.json").read_text(encoding="utf-8"))


def reopened(document):
    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return Document(buffer)


@override_settings(DEMO_MODE=True)
class GeneratedDocumentsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_accounts_list_every_test_account_with_its_password_and_the_warning(self):
        text = accounts_markdown(demo_accounts())
        accounts = EXPECTED["comptes_de_test"]
        for username in accounts["identifiants"]:
            with self.subTest(username=username):
                self.assertIn(f"| `{username}` | `{accounts['mot_de_passe']}` |", text)
        self.assertIn(WARNING, text)

    def test_word_accounts_have_one_table_per_profile(self):
        groups = demo_accounts()
        document = reopened(accounts_docx(groups))
        self.assertEqual(len(document.tables), len(groups))
        self.assertEqual([cell.text for cell in document.tables[0].rows[0].cells],
                         ["Identifiant", "Mot de passe", "Nom affiché", "Périmètre"])
        rows = sum(len(table.rows) - 1 for table in document.tables)
        self.assertEqual(rows, sum(len(accounts) for _role, accounts in groups))

    def test_demo_guide_covers_the_spec_sections(self):
        document = reopened(guide_docx(demo_accounts()))
        headings = [p.text for p in document.paragraphs if p.style.name.startswith("Heading")]
        for start in ("1. Démarrer", "2. Se connecter", "3. Mettre en ligne", "4. Ce que fait chaque page",
                      "5. Le scénario du jury", "6. Réinitialiser", "7. Si quelque chose ne marche pas"):
            with self.subTest(section=start):
                self.assertTrue(any(heading.startswith(start) for heading in headings))
        self.assertIn(WARNING, document.sections[0].footer.paragraphs[0].text)
