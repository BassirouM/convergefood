"""Dans un vrai navigateur : une entrée de stock saisie sans réseau est gardée sur le téléphone, puis part
une seule fois quand le réseau revient, et jamais sous un autre compte.

Le réseau est coupé pour le service worker seulement (route du contexte : Playwright la voit passer), comme quand
le téléphone ne capte plus au moment d'appuyer sur « Enregistrer »."""
from core.tests.browser import BrowserTestCase
from stock.models import StockItem, StockMovement

STOCK = "/ma-cooperative/stock/"
ENTRY = "/stocks/ESP/entree/ajouter/"
SENDINGS = "**/stocks/**"
SAVE = "#contenu form[method='post'] button[type='submit']"  # pas les formulaires du menu
WAIT_FOR_CONTROL = """() => new Promise((resolve, reject) => {
    if (navigator.serviceWorker.controller) { resolve(true); return; }
    navigator.serviceWorker.addEventListener("controllerchange", () => resolve(true));
    setTimeout(() => reject(new Error("le service worker ne contrôle pas la page")), 30000);  // premier lancement lent
})"""


def no_network(route):
    if route.request.service_worker:
        route.abort("internetdisconnected")
    else:
        route.continue_()


class OfflineSendingTests(BrowserTestCase):
    def controlled_page(self, username: str, path: str):
        """Une page que le service worker de l'application contrôle déjà (comme après une première visite)."""
        page = self.open_as(username, path)
        page.evaluate(WAIT_FOR_CONTROL)
        return page

    def keep_an_entry(self, page):
        page.goto(self.live_server_url + ENTRY)
        page.select_option("select[name='item']", str(StockItem.objects.get(code="riz_paddy").pk))
        page.fill("input[name='quantity']", "500")
        page.select_option("select[name='reason']", index=1)
        self.context.route(SENDINGS, no_network)
        page.click(SAVE)
        page.wait_for_selector("text=Envoi gardé sur ce téléphone")
        self.context.unroute(SENDINGS, no_network)

    def test_an_entry_made_without_network_is_kept_then_recorded_once(self):
        before = StockMovement.objects.count()
        page = self.controlled_page("coop.esp", STOCK)

        self.keep_an_entry(page)
        kept = StockMovement.objects.count()
        page.goto(self.live_server_url + STOCK)
        page.locator("[data-outbox-text]", has_text="il est enregistré").wait_for()

        self.assertEqual((kept, StockMovement.objects.count()), (before, before + 1))

    def test_an_entry_kept_for_one_account_never_leaves_under_another(self):
        before = StockMovement.objects.count()
        page = self.controlled_page("coop.esp", STOCK)
        self.keep_an_entry(page)

        other = self.open_as("membre.esp", "/ma-cooperative/")
        other.locator("[data-outbox]").wait_for(state="attached")
        other.wait_for_timeout(1500)

        self.assertEqual(StockMovement.objects.count(), before)
        self.assertTrue(other.locator("[data-outbox]").is_hidden())
