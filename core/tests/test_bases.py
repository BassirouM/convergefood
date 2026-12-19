"""Date simulée, pourcentages, typographie française, page de connexion."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from core import dates
from core.numbers import pct
from core.templatetags import fr

NBSP = " "
DOUALA = ZoneInfo("Africa/Douala")


class DatesTests(SimpleTestCase):
    @override_settings(DEMO_TODAY=date(2027, 4, 19))
    def test_today_returns_simulated_date(self):
        self.assertEqual(dates.today(), date(2027, 4, 19))

    @override_settings(DEMO_TODAY=None)
    def test_today_without_simulation_is_date_in_douala(self):
        self.assertEqual(dates.today(), timezone.now().astimezone(DOUALA).date())

    @override_settings(DEMO_TODAY=date(2027, 4, 19))
    def test_now_keeps_real_time_on_simulated_date(self):
        moment = dates.now()
        self.assertEqual(moment.date(), date(2027, 4, 19))
        self.assertTrue(timezone.is_aware(moment))
        self.assertEqual(moment.utcoffset(), timedelta(hours=1))


class PctTests(SimpleTestCase):
    def test_rounds_half_up(self):
        self.assertEqual(pct(54, 128), 42)
        self.assertEqual(pct(3, 8), 38)
        self.assertEqual(pct(1, 8), 13)
        self.assertEqual(pct(2, 3), 67)

    def test_zero_denominator_gives_zero(self):
        self.assertEqual(pct(0, 0), 0)
        self.assertEqual(pct(5, 0), 0)


class FrenchFiltersTests(SimpleTestCase):
    def test_date_fr_uses_premier_for_first_day(self):
        self.assertEqual(fr.date_fr(date(2027, 3, 1)), "1er mars 2027")

    def test_date_fr_full_and_short(self):
        self.assertEqual(fr.date_fr(date(2027, 4, 19)), "19 avril 2027")
        self.assertEqual(fr.date_fr(date(2027, 3, 1), "court"), "1er mars")
        self.assertEqual(fr.date_fr(None), "")

    def test_nombre_uses_comma_and_non_breaking_space(self):
        self.assertEqual(fr.nombre(Decimal("6.5")), "6,5")
        self.assertEqual(fr.nombre(1500), f"1{NBSP}500")
        self.assertEqual(fr.nombre(Decimal("10.00")), "10")
        self.assertEqual(fr.nombre(Decimal("1500.25")), f"1{NBSP}500,25")
        self.assertEqual(fr.nombre(None), "")

    def test_jours_singular_and_plural(self):
        self.assertEqual(fr.jours(1), "1 jour")
        self.assertEqual(fr.jours(0), "0 jour")
        self.assertEqual(fr.jours(19), "19 jours")

    def test_pct_filter_adds_non_breaking_space(self):
        self.assertEqual(fr.pct(42), f"42{NBSP}%")

    def test_heure_fr(self):
        self.assertEqual(fr.heure_fr(datetime(2027, 4, 19, 8, 12, tzinfo=DOUALA)), "8 h 12")
        self.assertEqual(fr.heure_fr(datetime(2027, 4, 19, 7, 0, tzinfo=DOUALA)), "7 h 00")


class LoginPageTests(TestCase):
    def test_login_page_is_in_french(self):
        response = self.client.get("/connexion/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Se connecter")
        self.assertContains(response, "Identifiant")
        self.assertContains(response, "Mot de passe")
        self.assertContains(response, '<p class="auth-lead auth-slogan">Agir ensemble, nourrir durablement.</p>', html=True)
        self.assertNotContains(response, "à partir de Kobo")

    @override_settings(DEMO_MODE=True, DEMO_TODAY=date(2027, 4, 19))
    def test_demo_banner_is_shown(self):
        response = self.client.get("/connexion/")
        self.assertContains(
            response, "Démonstration : données fictives. Date simulée : lundi 19 avril 2027."
        )

    @override_settings(DEMO_MODE=False)
    def test_demo_banner_hidden_outside_demo(self):
        response = self.client.get("/connexion/")
        self.assertNotContains(response, "Démonstration : données fictives")

    def test_wrong_password_shows_french_error(self):
        get_user_model().objects.create_user("essai", password="Bon-mot-2027")
        response = self.client.post("/connexion/", {"username": "essai", "password": "faux"})
        self.assertContains(response, "Identifiant ou mot de passe incorrect.")

    def test_home_requires_login(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith("/connexion/"))


class IconTests(SimpleTestCase):
    def test_icon_keeps_the_size_of_inner_shapes(self):
        from core.templatetags.ui import icon_svg

        svg = icon_svg("telephone")
        self.assertIn('<rect width="14" height="20"', svg)
        self.assertNotIn('width="24"', svg.split(">", 1)[0])  # la taille vient de la feuille de style

    def test_initial_lowercase_filter(self):
        self.assertEqual(fr.initiale_minuscule("Partenaire B"), "partenaire B")
        self.assertEqual(fr.initiale_minuscule(""), "")
