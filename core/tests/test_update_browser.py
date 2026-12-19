"""Dans un vrai navigateur : dès que le réseau revient, le téléphone cherche la nouvelle version et l'installe de
lui-même, sans bandeau ni rechargement ; les pages gardées pour le hors-ligne restent consultables après la mise à
jour, et les fichiers de la version précédente restent sur le téléphone le temps que ces pages soient rafraîchies."""
from django.test import override_settings

from core.tests.browser import BrowserTestCase
from core.tests.test_outbox_browser import WAIT_FOR_CONTROL, no_network

HOME = "/ma-cooperative/"
WAIT_UNTIL_KEPT = """(path) => new Promise((resolve, reject) => {
    const started = Date.now();
    const look = () => caches.match(path, { ignoreVary: true }).then((found) => {
        if (found) { resolve(true); return; }
        if (Date.now() - started > 15000) { reject(new Error("la page n'est pas gardée")); return; }
        setTimeout(look, 200);
    });
    look();
})"""
COUNT_CHECKS_WHEN_BACK_ONLINE = """() => navigator.serviceWorker.getRegistration("/").then((registration) =>
    new Promise((resolve) => {
        let checks = 0;
        registration.update = () => { checks += 1; return Promise.resolve(registration); };
        window.dispatchEvent(new Event("online"));
        setTimeout(() => resolve(checks), 800);
    }))"""
INSTALL_NEW_VERSION = """() => navigator.serviceWorker.getRegistration("/").then((registration) =>
    new Promise((resolve, reject) => {
        registration.addEventListener("updatefound", () => {
            const worker = registration.installing;
            worker.addEventListener("statechange", () => { if (worker.state === "activated") { resolve(true); } });
        });
        registration.update();
        setTimeout(() => reject(new Error("aucune nouvelle version installée")), 30000);
    }))"""
STATIC_CACHES = """() => caches.keys().then((names) =>
    names.filter((name) => name.indexOf("convergefood-static-") === 0).length)"""


class SilentUpdateTests(BrowserTestCase):
    def controlled_page(self):
        page = self.open_as("coop.esp", HOME)
        page.evaluate(WAIT_FOR_CONTROL)
        return page

    def test_the_phone_looks_for_a_new_version_when_the_network_comes_back(self):
        page = self.controlled_page()

        self.assertEqual(page.evaluate(COUNT_CHECKS_WHEN_BACK_ONLINE), 1)

    def test_pages_kept_for_offline_survive_a_new_version(self):
        page = self.controlled_page()
        page.goto(self.live_server_url + HOME)
        page.evaluate(WAIT_UNTIL_KEPT, HOME)
        page.evaluate("window.stillTheSamePage = true")

        with override_settings(APP_VERSION="9.9.9"):
            page.evaluate(INSTALL_NEW_VERSION)

        self.assertTrue(page.evaluate("window.stillTheSamePage === true"))
        self.assertEqual(page.evaluate(STATIC_CACHES), 2)
        self.context.route("**/*", no_network)
        page.goto(self.live_server_url + HOME)
        page.locator("[data-offline][data-kept]").wait_for()
