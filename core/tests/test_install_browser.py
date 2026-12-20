"""Dans un vrai navigateur : au lancement sur un téléphone, l'application propose de s'installer.

Sur Android, Chrome fabrique alors une vraie application à partir du site : rien à télécharger à la main."""
from core.tests.browser import BrowserTestCase

BAR = "[data-install-bar]"
# Ce que fait Chrome quand l'application peut s'installer sur ce téléphone.
OFFER = "window.dispatchEvent(new Event('beforeinstallprompt'))"
OFFER_WITH_PROMPT = """() => {
  const event = new Event('beforeinstallprompt');
  event.prompt = () => { window.installationOpened = true; };
  event.userChoice = Promise.resolve({outcome: 'accepted'});
  window.dispatchEvent(event);
}"""
# Ce que répond le navigateur quand l'application est ouverte depuis son icône de l'écran d'accueil.
OPENED_FROM_THE_HOME_SCREEN = """
const realMatchMedia = window.matchMedia.bind(window);
window.matchMedia = (query) => query.includes('display-mode: standalone')
  ? {matches: true, media: query, addEventListener() {}, removeEventListener() {}} : realMatchMedia(query);
"""
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/17.0 Mobile/15E148 Safari/604.1")


class InstallBarTests(BrowserTestCase):
    def sign_in_page(self, before_load: str = "", **device):
        context = self.context
        if device:
            context = self.browser.new_context(locale="fr-FR", **device)
            self.addCleanup(context.close)
        page = context.new_page()
        if before_load:
            page.add_init_script(before_load)
        page.goto(self.live_server_url + "/connexion/")
        return page

    def test_nothing_is_proposed_while_the_phone_cannot_install_the_application(self):
        page = self.sign_in_page()

        self.assertFalse(page.is_visible(BAR))

    def test_the_bar_proposes_the_installation_as_soon_as_the_phone_can(self):
        page = self.sign_in_page()

        page.evaluate(OFFER)

        self.assertTrue(page.is_visible(f"{BAR} [data-install]"))
        self.assertIn("Installer l'application", page.inner_text(BAR))

    def test_the_install_button_opens_the_installation_of_the_phone_then_the_bar_leaves(self):
        page = self.sign_in_page()
        page.evaluate(OFFER_WITH_PROMPT)

        page.click(f"{BAR} [data-install]")

        self.assertTrue(page.evaluate("window.installationOpened === true"))
        page.wait_for_selector(BAR, state="hidden")

    def test_later_hides_the_bar_on_this_page_and_on_the_next_ones(self):
        page = self.sign_in_page()
        page.evaluate(OFFER)

        page.click(f"{BAR} [data-install-later]")
        self.assertFalse(page.is_visible(BAR))

        page.reload()
        page.evaluate(OFFER)
        self.assertFalse(page.is_visible(BAR))

    def test_an_installed_application_no_longer_proposes_it(self):
        page = self.sign_in_page(before_load=OPENED_FROM_THE_HOME_SCREEN)

        page.evaluate(OFFER)

        self.assertFalse(page.is_visible(BAR))

    def test_an_iphone_is_told_the_two_gestures_since_it_has_no_install_button(self):
        page = self.sign_in_page(viewport={"width": 390, "height": 844}, user_agent=IPHONE)

        self.assertTrue(page.is_visible(BAR))
        self.assertIn("Partager", page.inner_text(BAR))
        self.assertFalse(page.is_visible(f"{BAR} [data-install]"))

    def test_the_bar_stays_away_on_a_computer_screen(self):
        page = self.sign_in_page(viewport={"width": 1366, "height": 768})

        page.evaluate(OFFER)

        self.assertFalse(page.is_visible(BAR))
