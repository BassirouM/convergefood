"""Dans un vrai navigateur : une photo est réduite sur le téléphone avant l'envoi, et un double appui sur
« Enregistrer » n'enregistre qu'une fois."""
import tempfile
from pathlib import Path

from PIL import Image

from core.tests.browser import BrowserTestCase
from stock.models import StockItem, StockMovement

PHOTO_SIDE = 3000


def big_photo(folder: str) -> Path:
    """Une photo de téléphone : 3 000 × 2 000 pixels, plusieurs Mo."""
    path = Path(folder) / "IMG_2027.jpg"
    Image.effect_noise((PHOTO_SIDE, 2000), 60).convert("RGB").save(path, "JPEG", quality=95)
    return path


class PhoneFormTests(BrowserTestCase):
    def test_a_photo_is_reduced_on_the_phone_before_it_leaves(self):
        photo = big_photo(tempfile.mkdtemp(prefix="cf-navigateur-"))
        page = self.open_as("coop.esp", "/engagements/ESP-06/declarer/")

        page.set_input_files("input[type='file']", str(photo))
        page.locator(".file-name", has_text="réduite").wait_for()  # sans évaluer de texte : la page l'interdit (CSP)

        sent = page.evaluate("""async () => {
            const file = document.querySelector("input[type='file']").files[0];
            const image = await createImageBitmap(file);
            return {name: file.name, type: file.type, size: file.size, side: Math.max(image.width, image.height)};
        }""")
        self.assertEqual((sent["name"], sent["type"], sent["side"]), ("IMG_2027.jpg", "image/jpeg", 1280))
        self.assertLess(sent["size"], photo.stat().st_size / 4)

    def test_a_double_tap_records_one_movement(self):
        before = StockMovement.objects.count()
        page = self.open_as("coop.esp", "/stocks/ESP/entree/ajouter/")
        page.select_option("select[name='item']", str(StockItem.objects.get(code="riz_paddy").pk))
        page.fill("input[name='quantity']", "500")
        page.select_option("select[name='reason']", index=1)

        page.dblclick("#contenu form[method='post'] button[type='submit']")  # pas les formulaires du menu
        page.wait_for_url("**/ma-cooperative/stock/")

        self.assertEqual(StockMovement.objects.count(), before + 1)
