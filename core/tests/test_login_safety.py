"""Sécurité de la connexion : essais limités, comptes d'administration fermés sur le lien public."""
from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings

from core.demo import run_demo_setup

TOO_MANY = "Trop d&#x27;essais pour cet identifiant : réessayez dans 15 minutes."
ADMIN_CLOSED = "Les comptes d&#x27;administration ne s&#x27;ouvrent pas par le lien public"


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class LoginSafetyTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def post(self, username, password, host="127.0.0.1", **headers):
        return self.client.post("/connexion/", {"username": username, "password": password}, HTTP_HOST=host, **headers)

    def through_tunnel(self, username, host="plain-words.trycloudflare.com"):
        """Requête arrivée par cloudflared : adresse locale, mais avec les en-têtes ajoutés par Cloudflare."""
        return self.post(username, settings.DEMO_PASSWORD, host=host, HTTP_CF_CONNECTING_IP="203.0.113.7",
                         HTTP_X_FORWARDED_FOR="203.0.113.7", HTTP_X_FORWARDED_PROTO="https")

    def test_five_wrong_passwords_lock_the_identifier_for_a_while(self):
        for _ in range(5):
            self.assertContains(self.post("suivi.maroua", "faux"), "Identifiant ou mot de passe incorrect.")
        response = self.post("suivi.maroua", settings.DEMO_PASSWORD)
        self.assertContains(response, TOO_MANY)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.post("agent.b", settings.DEMO_PASSWORD).status_code, 302)  # les autres comptes restent ouverts

    def test_success_clears_the_count(self):
        for _ in range(4):
            self.post("suivi.maroua", "faux")
        self.assertEqual(self.post("suivi.maroua", settings.DEMO_PASSWORD).status_code, 302)
        self.client.logout()
        for _ in range(4):
            self.post("suivi.maroua", "faux")
        self.assertEqual(self.post("suivi.maroua", settings.DEMO_PASSWORD).status_code, 302)

    @override_settings(PUBLIC_MODE=True, ALLOWED_HOSTS=["127.0.0.1", "testserver", ".trycloudflare.com"])
    def test_admin_account_is_closed_on_the_public_link_but_open_on_this_computer(self):
        self.assertContains(self.through_tunnel("admin"), ADMIN_CLOSED)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.through_tunnel("suivi.maroua").status_code, 302)
        self.client.logout()
        self.assertEqual(self.post("admin", settings.DEMO_PASSWORD).status_code, 302)

    @override_settings(PUBLIC_MODE=True, ALLOWED_HOSTS=["127.0.0.1", "testserver", ".trycloudflare.com"])
    def test_a_spoofed_local_host_through_the_tunnel_is_still_refused(self):
        self.assertContains(self.through_tunnel("admin", host="127.0.0.1"), ADMIN_CLOSED)
        self.assertContains(self.post("admin", settings.DEMO_PASSWORD, REMOTE_ADDR="198.51.100.4"), ADMIN_CLOSED)
