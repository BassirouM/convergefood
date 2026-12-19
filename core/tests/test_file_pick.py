"""Choix de fichier : bouton en français, assez grand pour le doigt, nom du fichier choisi à côté."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup

CASES = (
    ("suivi.maroua", "/kobo/simulation/", "Ajouter une photo", "Aucune photo choisie"),
    ("suivi.maroua", "/import/", "Choisir le fichier Excel", "Aucun fichier choisi"),
    ("suivi.maroua", "/prix/importer/", "Choisir un fichier", "Aucun fichier choisi"),
    ("coop.esp", "/ma-cooperative/documents/ajouter/", "Choisir un fichier", "Aucun fichier choisi"),
)


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class FilePickTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_every_file_field_gets_a_french_picker(self):
        for username, path, button, empty in CASES:
            with self.subTest(path=path):
                self.client.force_login(get_user_model().objects.get(username=username))
                response = self.client.get(path)
                self.assertContains(response, 'class="file-pick"', count=1)
                self.assertContains(response, button)
                self.assertContains(response, f'data-empty="{empty}"')
                self.assertContains(response, 'type="file"', count=1)
