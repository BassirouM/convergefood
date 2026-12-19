"""Images des messages de sensibilisation : une photo libre par message, créditée, remplaçable par l'image de l'équipe."""
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image

from core.demo import run_demo_setup
from core.testing import close_response
from sbcc.models import PHOTOS, SbccMessage

PHOTO_FOLDER = Path(settings.BASE_DIR) / "static" / "sbcc" / "photos"
CREDITS = Path(settings.BASE_DIR) / "docs" / "CREDITS_PHOTOS.md"


def user(username):
    return get_user_model().objects.get(username=username)


def png(name="affiche.png", size=(40, 30)):
    buffer = BytesIO()
    Image.new("RGB", size, "#009EDB").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class PhotoFileTests(SimpleTestCase):
    def test_every_photo_is_ready_light_and_listed_in_the_credits(self):
        credits = CREDITS.read_text(encoding="utf-8")
        for code, photo in PHOTOS.items():
            with self.subTest(code=code):
                path = PHOTO_FOLDER / f"{code.lower()}.jpg"
                with Image.open(path) as image:
                    self.assertEqual((image.format, image.size), ("JPEG", (800, 500)))
                    self.assertNotIn("exif", image.info)
                self.assertLess(path.stat().st_size, 200 * 1024)
                self.assertTrue(photo.alt and photo.author)
                self.assertTrue(photo.source_url.startswith("https://commons.wikimedia.org/wiki/File:"))
                self.assertIn(photo.source_url, credits)
                self.assertIn(photo.license_url, credits)

    def test_every_photo_has_a_light_version_for_phones(self):
        for code in PHOTOS:
            with self.subTest(code=code):
                path = PHOTO_FOLDER / f"{code.lower()}-480.webp"
                self.assertTrue(path.exists(), f"lancez outils/alleger_photos.py : {path.name} manque")
                with Image.open(path) as image:
                    self.assertEqual((image.format, image.size), ("WEBP", (480, 300)))
                self.assertLess(path.stat().st_size, 40 * 1024)

    def test_only_free_licences_that_allow_selling_the_application(self):
        for code, photo in PHOTOS.items():
            with self.subTest(code=code):
                self.assertRegex(photo.license, r"^(CC0|CC BY(-SA)? [0-9][.][0-9])$")
                self.assertTrue(photo.license_url.startswith("https://creativecommons.org/"))


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class MessageImageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_every_message_shows_its_photo_with_a_description(self):
        self.assertEqual(set(SbccMessage.objects.values_list("code", flat=True)), set(PHOTOS))
        for message in SbccMessage.objects.all():
            with self.subTest(code=message.code):
                self.assertTrue(message.picture_url.endswith(f"sbcc/photos/{message.code.lower()}.jpg"))
                self.assertEqual(message.picture_alt, PHOTOS[message.code].alt)
                self.assertEqual(message.picture_credit, PHOTOS[message.code])

    def test_messages_page_and_coop_tab_show_photos_and_credits(self):
        count = SbccMessage.objects.count()
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/sbcc/messages/")
        self.assertContains(response, 'class="msg-pic"', count=count)
        self.assertContains(response, 'class="msg-credit"', count=count)
        self.assertContains(response, "CC BY-SA 4.0")
        self.assertContains(response, "Imprimer les fiches")
        self.assertContains(response, 'class="msg-edit"', count=count)
        self.client.force_login(user("coop.esp"))
        response = self.client.get("/ma-cooperative/conseils/")
        self.assertContains(response, 'class="msg-pic-sm"')
        self.assertContains(response, 'class="msg-credit"')
        self.assertNotContains(response, 'class="msg-edit"')

    def test_phones_get_the_light_version_of_each_photo(self):
        self.client.force_login(user("coop.esp"))
        response = self.client.get("/ma-cooperative/conseils/")
        self.assertContains(response, '<source type="image/webp" srcset="/static/sbcc/photos/nut-0')
        self.assertContains(response, "-480.webp")
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/sbcc/messages/")
        self.assertContains(response, '<source media="(max-width: 700px)" type="image/webp" srcset="/static/sbcc/photos/nut-01-480.webp">')

    def test_team_replaces_the_photo_then_puts_it_back(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/sbcc/messages/NUT-01/image/", {"image": png()}, follow=True)
        self.assertContains(response, "Image enregistrée.")
        self.assertContains(response, 'class="msg-credit"', count=SbccMessage.objects.count() - 1)
        message = SbccMessage.objects.get(code="NUT-01")
        self.assertTrue(message.image.name.startswith("sbcc/"))
        self.assertEqual(message.picture_url, message.image.url)
        self.assertIsNone(message.picture_credit)
        stored = Path(message.image.path)
        small = Path(message.image_small.path)
        self.client.force_login(user("membre.esp"))
        for url in (message.image.url, message.image_small.url):
            served = self.client.get(url)
            self.assertEqual((served.status_code, served["Content-Type"]), (200, "image/webp"))
            close_response(served)
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/sbcc/messages/NUT-01/image/", {"retirer": "1"}, follow=True)
        self.assertContains(response, "La photo d&#x27;origine est remise.")
        message.refresh_from_db()
        self.assertFalse(message.image)
        self.assertFalse(message.image_small)
        self.assertFalse(stored.exists())
        self.assertFalse(small.exists())
        self.assertTrue(message.picture_url.endswith("sbcc/photos/nut-01.jpg"))

    def test_an_uploaded_image_is_reduced_and_gets_a_light_version_for_phones(self):
        self.client.force_login(user("suivi.maroua"))
        self.client.post("/sbcc/messages/HYG-02/image/", {"image": png(size=(2400, 1600))})
        message = SbccMessage.objects.get(code="HYG-02")
        with Image.open(message.image.path) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (1200, 800)))
        with Image.open(message.image_small.path) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (480, 320)))
        self.assertEqual(message.picture_small_url, message.image_small.url)
        first = Path(message.image.path), Path(message.image_small.path)
        self.client.post("/sbcc/messages/HYG-02/image/", {"image": png(size=(900, 600))})
        message.refresh_from_db()
        self.assertFalse(first[0].exists() or first[1].exists())
        self.assertTrue(Path(message.image_small.path).exists())

    def test_only_the_pam_team_changes_pictures(self):
        for username in ("agent.b", "lecteur", "agence.fao", "coop.esp", "membre.esp"):
            with self.subTest(username=username):
                self.client.force_login(user(username))
                response = self.client.post("/sbcc/messages/NUT-01/image/", {"image": png()})
                self.assertEqual(response.status_code, 403)
        self.assertFalse(SbccMessage.objects.get(code="NUT-01").image)

    def test_a_file_that_is_not_an_image_is_refused(self):
        self.client.force_login(user("suivi.maroua"))
        text = SimpleUploadedFile("affiche.png", b"pas une image", content_type="image/png")
        response = self.client.post("/sbcc/messages/HYG-01/image/", {"image": text}, follow=True)
        self.assertContains(response, "Image refusée")
        self.assertFalse(SbccMessage.objects.get(code="HYG-01").image)

    def test_a_phone_photo_holding_two_pictures_is_accepted(self):
        buffer = BytesIO()
        Image.new("RGB", (800, 600), "#009EDB").save(
            buffer, "MPO", save_all=True, append_images=[Image.new("RGB", (800, 600), "white")])
        photo = SimpleUploadedFile("photo.jpg", buffer.getvalue(), content_type="image/jpeg")
        self.client.force_login(user("suivi.maroua"))

        response = self.client.post("/sbcc/messages/GEN-01/image/", {"image": photo}, follow=True)

        self.assertContains(response, "Image enregistrée.")
        self.assertTrue(SbccMessage.objects.get(code="GEN-01").image_small)

    def test_get_and_unknown_message_change_nothing(self):
        self.client.force_login(user("suivi.maroua"))
        self.assertEqual(self.client.get("/sbcc/messages/NUT-01/image/").status_code, 405)
        self.assertEqual(self.client.post("/sbcc/messages/XXX-99/image/", {"image": png()}).status_code, 404)

    def test_demo_reset_removes_uploaded_pictures(self):
        self.client.force_login(user("suivi.maroua"))
        self.client.post("/sbcc/messages/NUT-02/image/", {"image": png()})
        stored = Path(SbccMessage.objects.get(code="NUT-02").image.path)
        self.assertTrue(stored.exists())
        run_demo_setup(reset=True)
        self.assertFalse(stored.exists())
        self.assertFalse(SbccMessage.objects.get(code="NUT-02").image)
