"""Guides d'utilisation (outils/generer_guides.py) : chaque image vient d'une capture du site de test, aucun mot de
passe ni aucune adresse de site, et chaque guide couvre ce qu'il promet."""
import re
import tempfile
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase
from docx import Document
from PIL import Image

from outils.captures import SHOTS
from outils.generer_guides import (COMPUTER_IMAGE_HEIGHT, COMPUTER_IMAGE_WIDTH, GUIDE_LIST, TRAINING, USER_GUIDE,
                                   Figure, docx, figures_of, markdown, texts_of, write_images)

SIZES = ("-ordinateur", "-telephone")


def reopened(document):
    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return Document(buffer)


class GuideContentTests(SimpleTestCase):
    def test_every_image_is_a_screenshot_of_the_test_site(self):
        captured = {f"{shot.name}{size}" for shot in SHOTS for size in SIZES}
        for guide in GUIDE_LIST:
            for figure in figures_of(guide):
                with self.subTest(guide=guide.filename, image=figure.name):
                    self.assertIn(figure.name, captured)

    def test_no_password_no_site_address_no_email_address(self):
        forbidden = re.compile(r"https?://|www\.|pythonanywhere|@[\w-]+\.\w", re.IGNORECASE)
        for guide in GUIDE_LIST:
            for text in texts_of(guide) + [markdown(guide)]:
                with self.subTest(guide=guide.filename, text=text[:60]):
                    self.assertNotIn(settings.DEMO_PASSWORD, text)
                    self.assertIsNone(forbidden.search(text))

    def test_the_user_guide_covers_every_profile_the_phone_and_the_installation(self):
        text = markdown(USER_GUIDE)
        for title in ("2. Se connecter", "3. Installer l'application sur le téléphone", "Sur Android (Chrome)",
                      "Sur iPhone (Safari)", "Sans réseau", "Les mises à jour", "4. La coordination",
                      "5. Les agences et le MINADER", "6. Les agents de terrain", "7. Les coopératives",
                      "Le profil et le diagnostic d'une coopérative", "Ajouter une évaluation de suivi",
                      "Corriger une erreur dans une fiche", "Importer les plans et les fiches du diagnostic",
                      "Les ressources du projet", "8. En cas de problème", "Choisir la langue : français ou anglais",
                      "Votre coopérative, et elle seule", "Lire le site en anglais"):
            with self.subTest(title=title):
                self.assertIn(title.replace(" :", "\u00a0:"), text)
        self.assertIn("8099", text)
        self.assertIn("| Agence ou institution (lecture) |", text)

    def test_the_training_module_is_for_cooperatives_with_sessions_and_a_final_check(self):
        text = markdown(TRAINING)
        self.assertEqual(len(re.findall(r"^### Séance \d", text, re.MULTILINE)), 8)
        for title in ("Pour le formateur", "Préparer la séance", "Questions et réponses attendues", "Je sais faire"):
            self.assertIn(title, text)
        self.assertIn("site de test", text)
        self.assertIn("ne montre que votre coopérative", text)
        self.assertTrue(all(figure.phone for figure in figures_of(TRAINING)))  # les coopératives : sur le téléphone

    def test_french_typography(self):
        for guide in GUIDE_LIST:
            text = markdown(guide)
            with self.subTest(guide=guide.filename):
                self.assertNotRegex(text, r"\w :|\w ;|\w \?|\w !")  # une espace insécable avant « : ; ? ! »
                self.assertIn("\u00a0:", text)


class GuideRenderingTests(SimpleTestCase):
    def test_images_are_written_light_and_the_word_guides_show_them(self):
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder) / "captures", Path(folder) / "images"
            source.mkdir()
            for figure in {figure.name: figure for guide in GUIDE_LIST for figure in figures_of(guide)}.values():
                size = (390, 844) if figure.phone else (1440, 2200)
                Image.new("RGB", size, (240, 244, 240)).save(source / f"{figure.name}.png")
            (target).mkdir()
            Image.new("RGB", (10, 10)).save(target / "ancienne-image.png")

            written, missing = write_images(GUIDE_LIST, source, target)

            self.assertEqual(missing, [])
            self.assertEqual(written, len(list(target.glob("*.png"))))
            self.assertFalse((target / "ancienne-image.png").exists())
            computer = next(figure for figure in figures_of(USER_GUIDE) if not figure.phone)
            self.assertEqual(Image.open(target / f"{computer.name}.png").size,
                             (COMPUTER_IMAGE_WIDTH, COMPUTER_IMAGE_HEIGHT))
            for guide in GUIDE_LIST:
                with self.subTest(guide=guide.filename):
                    document = reopened(docx(guide, target))
                    self.assertEqual(len(document.inline_shapes), len(figures_of(guide)) + 1)  # et le logo
                    headings = [p.text for p in document.paragraphs if p.style.name == "Heading 1"]
                    self.assertEqual(len(headings), len(guide.chapters))

    def test_each_list_of_steps_starts_again_at_one_in_word(self):
        with tempfile.TemporaryDirectory() as folder:
            document = reopened(docx(USER_GUIDE, Path(folder)))
        paragraphs = [p.text for p in document.paragraphs]
        after = paragraphs.index("Les fois suivantes") + 1
        self.assertTrue(paragraphs[after].startswith("1.\t"), paragraphs[after])
        self.assertTrue(paragraphs[after + 1].startswith("2.\t"), paragraphs[after + 1])
        plain = paragraphs[paragraphs.index("Ce qu'il faut") + 1]
        self.assertFalse(plain[:1].isdigit(), plain)  # une simple liste, sans numéros

    def test_a_missing_screenshot_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            written, missing = write_images([TRAINING], Path(folder), Path(folder) / "images")
        self.assertEqual(written, 0)
        self.assertEqual(missing, sorted({figure.name for figure in figures_of(TRAINING)}))

    def test_a_phone_screenshot_keeps_its_size(self):
        figure = Figure("coop-accueil-telephone", "L'accueil.")
        self.assertTrue(figure.phone)
        self.assertFalse(Figure("accueil-ordinateur", "L'accueil.").phone)
