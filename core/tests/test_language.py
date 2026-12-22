"""Le site en français et en anglais.

Le français reste la langue de départ, quel que soit le réglage du téléphone. Les boutons « Français » et « English »
changent la langue : le navigateur la garde, et le compte aussi une fois connecté. Chaque langue a ses formats :
« 1 500 », « 6,5 », « 42 % », « 19 avril 2027 » ; « 1,500 », « 6.5 », « 42% », « 19 April 2027 ».
"""
import json
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.utils import translation

from core.dates import DOUALA
from core.templatetags import fr
from kobo.tests.test_kobo import make_user

LANGUAGE_URL = "/langue/"
APP_JS = Path(settings.BASE_DIR) / "static" / "js" / "app.js"


def choose(client, language, following="/connexion/"):
    return client.post(LANGUAGE_URL, {"langue": language, "suivant": following})


class LanguageChoiceTests(TestCase):
    def test_french_is_the_default_whatever_the_phone_setting(self):
        response = self.client.get("/connexion/", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")

        self.assertContains(response, '<html lang="fr">')
        self.assertEqual(response["Content-Language"], "fr")

    def test_the_sign_in_page_offers_both_languages(self):
        response = self.client.get("/connexion/")

        self.assertContains(response, f'action="{LANGUAGE_URL}"')
        self.assertContains(response, 'value="en" lang="en"')
        self.assertContains(response, ">English</button>")
        self.assertContains(response, ">Français</button>")

    def test_choosing_english_is_kept_by_the_browser(self):
        response = choose(self.client, "en")

        self.assertRedirects(response, "/connexion/", fetch_redirect_response=False)
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")
        page = self.client.get("/connexion/")
        self.assertContains(page, '<html lang="en">')
        self.assertEqual(page["Content-Language"], "en")

    def test_back_to_french(self):
        choose(self.client, "en")
        choose(self.client, "fr")

        self.assertContains(self.client.get("/connexion/"), '<html lang="fr">')

    def test_an_unknown_language_changes_nothing(self):
        response = choose(self.client, "de")

        self.assertEqual(response.status_code, 400)
        self.assertNotIn(settings.LANGUAGE_COOKIE_NAME, response.cookies)

    def test_the_choice_is_a_form_not_a_link(self):
        self.assertEqual(self.client.get(LANGUAGE_URL).status_code, 405)

    def test_a_return_address_on_another_site_leads_home(self):
        response = choose(self.client, "en", "https://exemple.org/")

        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_a_signed_in_choice_follows_the_account_to_another_device(self):
        user = make_user("suivi.langue", "suivi")
        self.client.force_login(user)

        choose(self.client, "en", "/")

        user.profile.refresh_from_db()
        self.assertEqual(user.profile.language, "en")
        other_device = self.client_class()
        other_device.force_login(user)
        self.assertContains(other_device.get("/a-propos/"), '<html lang="en">')

    def test_the_account_language_wins_over_the_browser(self):
        user = make_user("suivi.anglais", "suivi")
        user.profile.language = "en"
        user.profile.save(update_fields=["language"])
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
        self.client.force_login(user)

        self.assertContains(self.client.get("/a-propos/"), '<html lang="en">')

    def test_the_user_menu_offers_both_languages(self):
        self.client.force_login(make_user("suivi.menu", "suivi"))

        response = self.client.get("/")

        self.assertContains(response, f'action="{LANGUAGE_URL}"')
        self.assertContains(response, ">English</button>")

    def test_an_account_waiting_for_access_can_still_change_language(self):
        self.client.force_login(make_user("membre.attente", "membre"))

        response = choose(self.client, "en", "/acces-en-attente/")

        self.assertRedirects(response, "/acces-en-attente/", fetch_redirect_response=False)
        self.assertEqual(response.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")

    def test_pages_kept_offline_in_the_other_language_are_dropped(self):
        script = APP_JS.read_text(encoding="utf-8")

        self.assertIn("document.documentElement.lang", script)
        self.assertIn("convergefood-langue", script)


class ManifestLanguageTests(TestCase):
    def test_the_english_manifest(self):
        data = json.loads(self.client.get("/manifest.webmanifest?lang=en").content)

        self.assertEqual(data["lang"], "en")
        self.assertIn("Acting together", data["description"])

    def test_the_french_manifest_is_unchanged(self):
        data = json.loads(self.client.get("/manifest.webmanifest").content)

        self.assertEqual(data["lang"], "fr")
        self.assertIn("Agir ensemble", data["description"])

    def test_each_page_links_the_manifest_of_its_language(self):
        self.assertContains(self.client.get("/connexion/"), 'href="/manifest.webmanifest"')
        choose(self.client, "en")
        self.assertContains(self.client.get("/connexion/"), 'href="/manifest.webmanifest?lang=en"')


class EnglishFormatTests(SimpleTestCase):
    def test_numbers(self):
        with translation.override("en"):
            self.assertEqual(fr.nombre(1500), "1,500")
            self.assertEqual(fr.nombre(6.5), "6.5")
            self.assertEqual(fr.nombre(-1234567.25), "\u22121,234,567.25")
            self.assertEqual(fr.pct(42), "42%")
            self.assertEqual(fr.signe_pct(18), "+18%")
            self.assertEqual(fr.signe_pct(-16), "\u221216%")
            self.assertEqual(fr.fcfa(2550), "2,550\u00a0FCFA")
            self.assertEqual(fr.quantity_with_unit(6.5, "t"), "6.5\u00a0t")

    def test_dates_and_times(self):
        moment = datetime(2027, 4, 19, 8, 12, tzinfo=DOUALA)
        with translation.override("en"):
            self.assertEqual(fr.date_fr(date(2027, 4, 19)), "19 April 2027")
            self.assertEqual(fr.date_fr(date(2027, 3, 1), "court"), "1 March")
            self.assertEqual(fr.date_fr(date(2027, 4, 19), "long"), "Monday 19 April 2027")
            self.assertEqual(fr.mois_fr(date(2027, 4, 19)), "April 2027")
            self.assertEqual(fr.mois_fr(date(2027, 4, 19), "court"), "Apr")
            self.assertEqual(fr.mois_fr(date(2027, 4, 19), "seul"), "April")
            self.assertEqual(fr.heure_fr(moment), "8:12")
            self.assertEqual(fr.date_heure_fr(moment), "19 April 2027 at 8:12")

    def test_counted_words_follow_the_english_rule(self):
        with translation.override("en"):
            self.assertEqual(fr.jours(0), "0 days")
            self.assertEqual(fr.jours(1), "1 day")
            self.assertEqual(fr.jours(19), "19 days")
            self.assertEqual(fr.pluriel(0, "commitment,commitments"), "commitments")
            self.assertEqual(fr.pluriel(1, "commitment,commitments"), "commitment")
            self.assertEqual(fr.pluriel(2), "s")

    def test_french_formats_are_unchanged(self):
        with translation.override("fr"):
            self.assertEqual(fr.nombre(1500), "1\u00a0500")
            self.assertEqual(fr.nombre(6.5), "6,5")
            self.assertEqual(fr.pct(42), "42\u00a0%")
            self.assertEqual(fr.date_fr(date(2027, 3, 1), "court"), "1er mars")
            self.assertEqual(fr.heure_fr(datetime(2027, 4, 19, 8, 12, tzinfo=DOUALA)), "8 h 12")
            self.assertEqual(fr.jours(0), "0 jour")
            self.assertEqual(fr.pluriel(0, "engagement,engagements"), "engagement")
