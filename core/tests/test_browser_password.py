"""Dans un vrai navigateur : on peut afficher le mot de passe en le tapant sur un petit clavier."""
from core.tests.browser import BrowserTestCase

SHOW = "Afficher le mot de passe"


class ShowPasswordTests(BrowserTestCase):
    def test_the_password_can_be_shown_while_typing_it(self):
        page = self.context.new_page()
        page.goto(self.live_server_url + "/connexion/")
        page.fill("#id_password", "essai")

        page.get_by_label(SHOW).check()
        self.assertEqual(page.get_attribute("#id_password", "type"), "text")

        page.get_by_label(SHOW).uncheck()
        self.assertEqual(page.get_attribute("#id_password", "type"), "password")

    def test_the_password_is_hidden_again_when_the_form_leaves(self):
        page = self.context.new_page()
        page.goto(self.live_server_url + "/connexion/")
        page.fill("#id_username", "coop.esp")
        page.fill("#id_password", "mauvais")
        page.get_by_label(SHOW).check()

        page.evaluate("document.querySelector('#id_password').form.dispatchEvent(new Event('submit'))")

        self.assertEqual(page.get_attribute("#id_password", "type"), "password")
