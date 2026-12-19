"""Sécurité de production (en-têtes du navigateur, limites partagées, contrôle de déploiement de Django)."""
import os
import re
import subprocess
import sys
from datetime import timedelta
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from core import network, throttle
from core.models import RateLimit

INLINE_HANDLER = re.compile(r"\son(click|change|submit|load|error|input|keyup|keydown|focus|blur)\s*=", re.IGNORECASE)
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
PRODUCTION = {"DEMO_MODE": "0", "DEBUG": "0", "PUBLIC_MODE": "0", "PUBLIC_URL": "https://suivi.exemple.org",
              "SECURE_HSTS_SECONDS": "2592000"}


class BrowserHeadersTests(TestCase):
    def test_pages_tell_the_browser_to_load_only_what_the_application_serves(self):
        policy = self.client.get("/connexion/").headers["Content-Security-Policy"]

        for rule in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "base-uri 'self'",
                     "form-action 'self'", "frame-ancestors 'none'"):
            with self.subTest(rule=rule):
                self.assertIn(rule, policy)
        self.assertNotIn("'unsafe-inline'", policy.split("script-src")[1].split(";")[0])
        self.assertNotIn("http", policy)  # aucun site extérieur

    def test_small_pictures_written_inside_the_style_sheet_are_allowed(self):
        """Les flèches des listes déroulantes sont des images « data: » de la feuille de style : sans cette
        permission, le navigateur les bloque (constaté dans un vrai navigateur)."""
        policy = self.client.get("/connexion/").headers["Content-Security-Policy"]

        self.assertIn("img-src 'self' data:", policy)

    def test_pages_switch_off_the_phone_features_the_application_never_uses(self):
        features = self.client.get("/connexion/").headers["Permissions-Policy"]

        for feature in ("geolocation=()", "microphone=()", "camera=()"):
            with self.subTest(feature=feature):
                self.assertIn(feature, features)

    def test_no_template_carries_a_script_inside_the_page(self):
        """La règle « script-src 'self' » bloque tout script écrit dans la page : un gabarit qui en ajoute un
        (dans un module, par exemple) cesserait de marcher sans message. Le script va dans un fichier de static/."""
        for folder in [Path(settings.BASE_DIR) / "templates", *Path(settings.BASE_DIR).glob("*/templates")]:
            for path in folder.rglob("*.html"):
                text = path.read_text(encoding="utf-8")
                with self.subTest(template=str(path.relative_to(settings.BASE_DIR))):
                    self.assertIsNone(INLINE_SCRIPT.search(text))
                    self.assertIsNone(INLINE_HANDLER.search(text))


class ThrottleTests(TestCase):
    def test_each_hit_counts_and_another_identifier_is_not_affected(self):
        throttle.hit("essai", "coop.esp", 900)
        total = throttle.hit("essai", "coop.esp", 900)

        self.assertEqual(total, 2)
        self.assertEqual(throttle.count("essai", "coop.esp"), 2)
        self.assertEqual(throttle.count("essai", "coop.lum"), 0)
        self.assertEqual(throttle.count("autre", "coop.esp"), 0)

    def test_the_count_ends_after_the_delay_following_the_last_hit(self):
        start = timezone.now()
        with mock.patch("django.utils.timezone.now", return_value=start):
            throttle.hit("essai", "coop.esp", 900)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(seconds=600)):
            throttle.hit("essai", "coop.esp", 900)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(seconds=1400)):
            self.assertEqual(throttle.count("essai", "coop.esp"), 2)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(seconds=1501)):
            self.assertEqual(throttle.count("essai", "coop.esp"), 0)

    def test_clear_forgets_the_count(self):
        throttle.hit("essai", "coop.esp", 900)

        throttle.clear("essai", "coop.esp")

        self.assertEqual(throttle.count("essai", "coop.esp"), 0)
        self.assertFalse(RateLimit.objects.exists())

    def test_what_was_typed_is_not_kept_in_clear(self):
        """On tape parfois son mot de passe dans la case de l'identifiant : la base n'en garde qu'une empreinte."""
        throttle.hit("connexion", "MonMotDePasse-2027", 900)

        row = RateLimit.objects.get()
        self.assertNotIn("monmotdepasse", (row.key + row.scope).lower())
        self.assertEqual(len(row.key), 64)

    def test_ended_counts_are_removed_at_the_next_hit(self):
        start = timezone.now()
        with mock.patch("django.utils.timezone.now", return_value=start):
            throttle.hit("essai", "ancien", 60)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(seconds=120)):
            throttle.hit("essai", "nouveau", 60)

        self.assertEqual(RateLimit.objects.count(), 1)


class SharedLimitsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user("coop.esp", password="Bon-Mot-2027")

    def wrong_password(self):
        return self.client.post("/connexion/", {"username": "coop.esp", "password": "faux"})

    def test_the_login_lock_is_shared_by_every_process_and_survives_a_restart(self):
        for _ in range(5):
            self.wrong_password()
        cache.clear()  # la mémoire d'un processus, perdue au redémarrage ou absente d'un second processus

        response = self.client.post("/connexion/", {"username": "coop.esp", "password": "Bon-Mot-2027"})

        self.assertContains(response, "Trop d&#x27;essais pour cet identifiant")

    @override_settings(ACCESS_REQUEST_LIMIT=2, PUBLIC_URL="https://suivi.exemple.org")
    def test_behind_the_relay_the_access_request_limit_counts_each_visitor_separately(self):
        """Derrière le relais HTTPS, toutes les requêtes arrivent de 127.0.0.1 : la limite suit l'adresse du
        visiteur, donnée par le relais."""
        for _ in range(3):
            self.client.post("/demander-un-acces/", {}, REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="197.159.2.10")

        blocked = self.client.post("/demander-un-acces/", {}, REMOTE_ADDR="127.0.0.1",
                                   HTTP_X_FORWARDED_FOR="197.159.2.10")
        other = self.client.post("/demander-un-acces/", {}, REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="41.202.7.77")

        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(other.status_code, 200)


class ClientAddressTests(SimpleTestCase):
    def request(self, **meta):
        return RequestFactory().get("/", **meta)

    @override_settings(PUBLIC_URL="", PUBLIC_MODE=False)
    def test_without_a_relay_the_forwarded_header_is_ignored(self):
        request = self.request(REMOTE_ADDR="192.168.1.20", HTTP_X_FORWARDED_FOR="8.8.8.8")

        self.assertEqual(network.client_ip(request), "192.168.1.20")

    @override_settings(PUBLIC_URL="https://suivi.exemple.org")
    def test_behind_the_relay_the_address_is_the_last_one_the_relay_added(self):
        """Le visiteur peut écrire ce qu'il veut au début de l'en-tête ; le relais ajoute la vraie adresse à la fin."""
        request = self.request(REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="1.2.3.4, 197.159.2.10")

        self.assertEqual(network.client_ip(request), "197.159.2.10")

    @override_settings(PUBLIC_URL="https://suivi.exemple.org")
    def test_behind_the_relay_a_missing_or_odd_header_falls_back_to_the_connection(self):
        self.assertEqual(network.client_ip(self.request(REMOTE_ADDR="127.0.0.1")), "127.0.0.1")
        odd = self.request(REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="<script>, pas-une-adresse")
        self.assertEqual(network.client_ip(odd), "127.0.0.1")


class DeploymentCheckTests(SimpleTestCase):
    def test_production_settings_pass_the_deployment_check_of_django(self):
        environment = {**os.environ, **PRODUCTION}

        result = subprocess.run([sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
                                cwd=settings.BASE_DIR, env=environment, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=120, check=False)

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_production_redirects_to_https_and_tells_browsers_to_stay_there(self):
        script = ("import django; from django.conf import settings; django.setup(); "
                  "print(settings.SECURE_SSL_REDIRECT, settings.SESSION_COOKIE_SECURE, settings.CSRF_COOKIE_SECURE, "
                  "settings.SECURE_HSTS_SECONDS)")
        environment = {**os.environ, **PRODUCTION, "DJANGO_SETTINGS_MODULE": "convergefood.settings"}

        result = subprocess.run([sys.executable, "-c", script], cwd=settings.BASE_DIR, env=environment,
                                capture_output=True, text=True, timeout=120, check=False)

        self.assertEqual(result.stdout.split(), ["True", "True", "True", "2592000"], result.stderr)

    def test_production_uses_the_real_date_even_if_a_demo_date_is_left_in_the_settings(self):
        script = ("import django; django.setup(); from zoneinfo import ZoneInfo; from django.utils import timezone; "
                  "from core import dates; real = timezone.now().astimezone(ZoneInfo('Africa/Douala')).date(); "
                  "print(dates.today() == real, dates.now().date() == real)")
        environment = {**os.environ, **PRODUCTION, "DEMO_TODAY": "2027-04-19",
                       "DJANGO_SETTINGS_MODULE": "convergefood.settings"}

        result = subprocess.run([sys.executable, "-c", script], cwd=settings.BASE_DIR, env=environment,
                                capture_output=True, text=True, timeout=120, check=False)

        self.assertEqual(result.stdout.split(), ["True", "True"], result.stderr)
