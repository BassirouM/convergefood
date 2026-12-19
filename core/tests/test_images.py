"""Images allégées pour le réseau 3G (taille réduite, orientation corrigée, métadonnées retirées)."""
from io import BytesIO

from django.test import SimpleTestCase
from PIL import Image

from core import images

GPS_IFD = 0x8825
ORIENTATION = 0x0112
ROTATED_90 = 6


def picture(size=(3000, 2000), image_format="JPEG", mode="RGB", exif=None) -> bytes:
    buffer = BytesIO()
    options = {"exif": exif} if exif is not None else {}
    Image.new(mode, size, (0, 158, 219, 128) if mode == "RGBA" else (0, 158, 219)).save(buffer, image_format, **options)
    return buffer.getvalue()


def opened(data: bytes) -> Image.Image:
    return Image.open(BytesIO(data))


class ReduceTests(SimpleTestCase):
    def test_a_large_photo_is_reduced_to_the_requested_side(self):
        original = picture((3000, 2000))

        reduced = images.reduce(original, 1280)

        self.assertEqual(opened(reduced).size, (1280, 853))
        self.assertEqual(opened(reduced).format, "JPEG")
        self.assertLess(len(reduced), len(original))

    def test_a_small_photo_is_not_enlarged(self):
        reduced = images.reduce(picture((300, 200)), 1280)

        self.assertEqual(opened(reduced).size, (300, 200))

    def test_position_and_other_metadata_are_removed(self):
        exif = Image.Exif()
        exif[GPS_IFD] = {1: "N", 2: (10.0, 35.0, 0.0), 3: "E", 4: (14.0, 19.0, 0.0)}
        exif[0x010F] = "Fabricant du téléphone"

        reduced = images.reduce(picture((800, 600), exif=exif), 1280)

        self.assertEqual(dict(opened(reduced).getexif()), {})

    def test_orientation_is_applied_before_the_metadata_is_removed(self):
        exif = Image.Exif()
        exif[ORIENTATION] = ROTATED_90

        reduced = images.reduce(picture((400, 200), exif=exif), 1280)

        self.assertEqual(opened(reduced).size, (200, 400))

    def test_webp_keeps_the_transparency_of_a_drawing(self):
        reduced = images.reduce(picture((900, 600), "PNG", "RGBA"), 480, image_format="WEBP")

        self.assertEqual((opened(reduced).format, opened(reduced).size), ("WEBP", (480, 320)))
        self.assertEqual(opened(reduced).convert("RGBA").getpixel((10, 10))[3], 128)

    def test_jpeg_puts_a_transparent_drawing_on_white(self):
        reduced = images.reduce(picture((90, 60), "PNG", "RGBA"), 480)

        red, green, blue = opened(reduced).convert("RGB").getpixel((10, 10))
        self.assertGreater(red, 100)  # bleu à moitié transparent sur blanc : plus clair que le bleu d'origine

    def test_a_phone_photo_holding_two_pictures_is_read(self):
        """Certains téléphones enregistrent un fichier « MPO » : un JPEG qui contient deux images."""
        buffer = BytesIO()
        Image.new("RGB", (800, 600), (0, 158, 219)).save(
            buffer, "MPO", save_all=True, append_images=[Image.new("RGB", (800, 600), "white")])
        self.assertEqual(opened(buffer.getvalue()).format, "MPO")

        reduced = images.reduce(buffer.getvalue(), 480)

        self.assertEqual((opened(reduced).format, opened(reduced).size), ("JPEG", (480, 360)))

    def test_a_format_outside_the_short_list_gives_nothing(self):
        buffer = BytesIO()
        Image.new("P", (10, 10)).save(buffer, "GIF")

        self.assertIsNone(images.reduce(buffer.getvalue(), 480))

    def test_a_file_that_is_not_an_image_gives_nothing(self):
        self.assertIsNone(images.reduce(b"pas une image", 1280))
