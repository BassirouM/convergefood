"""Lien public temporaire (tunnel rapide Cloudflare, jamais lancé par les tests) et page « Partager »."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings

from core.demo import run_demo_setup
from core.views_share import qr_svg
from outils.mettre_en_ligne import parse_tunnel_url

LINK = "https://plain-words-like-these.trycloudflare.com"
NOTE = "Ce lien marche tant que la fenêtre METTRE EN LIGNE reste ouverte. Données fictives uniquement."


class TunnelOutputTests(SimpleTestCase):
    def test_link_in_the_cloudflared_frame(self):
        line = f"2027-04-19T07:58:11Z INF |  {LINK}                                      |"
        self.assertEqual(parse_tunnel_url(line), LINK)

    def test_link_in_a_plain_sentence(self):
        line = ("2027-04-19T07:58:11Z INF Your quick Tunnel has been created! Visit it at (it may take some time "
                "to be reachable): https://Seasonal-Deck-42.trycloudflare.com")
        self.assertEqual(parse_tunnel_url(line), "https://seasonal-deck-42.trycloudflare.com")

    def test_other_cloudflared_lines_give_nothing(self):
        for line in (
            "2027-04-19T07:58:10Z INF Requesting new quick Tunnel on trycloudflare.com...",
            "2027-04-19T07:58:11Z INF +--------------------------------------------------------------------+",
            "2027-04-19T07:58:10Z INF Thank you for trying Cloudflare Tunnel. Read more: "
            "https://developers.cloudflare.com/cloudflare-one/connections/connect-apps",
            '2027-04-19T07:58:10Z ERR failed to request quick Tunnel: Post "https://api.trycloudflare.com/tunnel": '
            "dial tcp: lookup api.trycloudflare.com: no such host",
            "",
        ):
            with self.subTest(line=line):
                self.assertIsNone(parse_tunnel_url(line))


class PublicModeSettingsTests(SimpleTestCase):
    def test_public_mode_closes_debug_and_trusts_only_the_tunnel(self):
        code = ("import json, django; django.setup(); from django.conf import settings as s; "
                "print(json.dumps([s.DEBUG, s.PUBLIC_MODE, s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS, "
                "list(s.SECURE_PROXY_SSL_HEADER)]))")
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "convergefood.settings", "PUBLIC_MODE": "1", "DEBUG": "1"}
        result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True,
                                text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        debug, public, hosts, origins, proxy = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual((debug, public), (False, True))
        self.assertIn(".trycloudflare.com", hosts)
        self.assertEqual(origins, ["https://*.trycloudflare.com"])
        self.assertEqual(proxy, ["HTTP_X_FORWARDED_PROTO", "https"])


class DurableHostingSettingsTests(SimpleTestCase):
    """Hébergement durable derrière un relais HTTPS (Caddy) : PUBLIC_URL suffit à faire confiance à l'adresse."""

    def read_settings(self, **variables):
        code = ("import json, django; django.setup(); from django.conf import settings as s; "
                "print(json.dumps([s.ALLOWED_HOSTS, s.CSRF_TRUSTED_ORIGINS, list(s.SECURE_PROXY_SSL_HEADER or []), "
                "s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE]))")
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "convergefood.settings", "PUBLIC_MODE": "0", **variables}
        result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True,
                                text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_https_public_address_is_trusted_with_secure_cookies(self):
        hosts, origins, proxy, session_secure, csrf_secure = self.read_settings(
            PUBLIC_URL="https://suivi.convergefood.example.org/")
        self.assertIn("suivi.convergefood.example.org", hosts)
        self.assertEqual(origins, ["https://suivi.convergefood.example.org"])
        self.assertEqual(proxy, ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertEqual((session_secure, csrf_secure), (True, True))

    def test_sender_address_comes_from_the_settings_file(self):
        code = ("import django; django.setup(); from django.conf import settings as s; print(s.DEFAULT_FROM_EMAIL)")
        env = {**os.environ, "DJANGO_SETTINGS_MODULE": "convergefood.settings",
               "DEFAULT_FROM_EMAIL": "Suivi ConvergeFood <suivi@pam.example.org>"}
        result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env, capture_output=True,
                                text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip().splitlines()[-1], "Suivi ConvergeFood <suivi@pam.example.org>")

    def test_strict_transport_security_is_chosen_in_the_settings_file(self):
        code = "import django; django.setup(); from django.conf import settings as s; print(s.SECURE_HSTS_SECONDS)"
        for value, expected in (("", "0"), ("2592000", "2592000")):
            with self.subTest(value=value):
                env = {**os.environ, "DJANGO_SETTINGS_MODULE": "convergefood.settings", "SECURE_HSTS_SECONDS": value}
                result = subprocess.run([sys.executable, "-c", code], cwd=settings.BASE_DIR, env=env,
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip().splitlines()[-1], expected)

    def test_without_public_address_nothing_more_is_trusted(self):
        hosts, origins, proxy, session_secure, csrf_secure = self.read_settings(PUBLIC_URL="")
        self.assertEqual(hosts, ["127.0.0.1", "localhost", "[::1]", "testserver"])
        self.assertEqual((origins, proxy, session_secure, csrf_secure), ([], [], False, False))


class QrCodeTests(SimpleTestCase):
    def test_qr_code_is_an_inline_svg_image_with_a_label(self):
        svg = qr_svg(LINK)
        self.assertTrue(svg.startswith('<svg class="qr"'))
        self.assertIn('role="img"', svg)
        self.assertIn(f'aria-label="QR code du lien {LINK}"', svg)
        self.assertIn('viewBox="0 0 37 37"', svg)  # version 4 (33 modules) en correction M, marge de 2 modules


@override_settings(DEMO_MODE=True, PUBLIC_MODE=True, PUBLIC_URL="")
class SharePageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.link_file = Path(folder.name) / "lien_public.txt"
        self.client.force_login(get_user_model().objects.get(username="suivi.maroua"))

    def page(self):
        with self.settings(PUBLIC_LINK_FILE=self.link_file):
            return self.client.get("/partager/")

    def test_link_from_the_tunnel_file_with_qr_code_and_copy_button(self):
        self.link_file.write_text(LINK + chr(10), encoding="utf-8")
        response = self.page()
        self.assertContains(response, f'<a href="{LINK}" id="lien-public">{LINK}</a>', html=False)
        self.assertContains(response, '<svg class="qr"')
        self.assertContains(response, 'data-copy="#lien-public"')
        self.assertContains(response, "Copier le lien")
        self.assertContains(response, NOTE)

    def test_without_link_one_sentence_says_how_to_get_one(self):
        response = self.page()
        self.assertContains(response, "Aucun lien public pour l'instant")
        self.assertContains(response, "double-cliquez sur METTRE_EN_LIGNE.bat")
        self.assertNotContains(response, '<svg class="qr"')

    def test_old_link_is_ignored_when_the_server_is_not_the_public_one(self):
        self.link_file.write_text(LINK, encoding="utf-8")
        with self.settings(PUBLIC_MODE=False):
            response = self.page()
        self.assertNotContains(response, LINK)
        self.assertContains(response, "Aucun lien public pour l'instant")

    def test_unexpected_file_content_is_not_shown(self):
        for content in ("javascript:alert(1)", "http://exemple.org", "https://exemple.org/<script>"):
            with self.subTest(content=content):
                self.link_file.write_text(content, encoding="utf-8")
                response = self.page()
                self.assertNotContains(response, '<svg class="qr"')
                self.assertNotContains(response, "alert(1)")

    def test_hosted_address_is_shared_without_the_tunnel(self):
        with self.settings(PUBLIC_URL="https://convergefood.exemple.org/", PUBLIC_MODE=False):
            response = self.page()
        self.assertContains(response, 'id="lien-public">https://convergefood.exemple.org/</a>')
        self.assertContains(response, "Adresse de l'application hébergée.")
        self.assertNotContains(response, NOTE)

    def test_page_says_who_uses_the_link_and_is_in_the_menu(self):
        response = self.page()
        self.assertContains(response, "Installer l'application")
        self.assertContains(response, "tableau de bord")
        self.assertContains(response, 'href="/partager/"')
