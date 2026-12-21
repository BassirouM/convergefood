"""La page de connexion présente le programme sans mettre une agence en avant : le slogan, les régions de mise
en œuvre, puis les partenaires (le gouvernement, les agences par ordre alphabétique, le bailleur)."""
from pathlib import Path
from unittest import mock

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase

from core import programme
from plans import constants


PARTNER_KEYS = ["cameroun", "fao", "onudi", "pam", "uncdf", "unep", "joint-sdg-fund"]
LOGOS_BUDGET_KB = 40  # les sept logos ensemble : sur un réseau 3G faible, 10 Ko demandent déjà une demi-seconde


class PartnerLogoTests(SimpleTestCase):
    def files(self) -> list[Path]:
        return [Path(finders.find(programme.logo_file(key))) for key in PARTNER_KEYS]

    def test_each_partner_has_its_logo_file(self):
        for key in PARTNER_KEYS:
            with self.subTest(key):
                self.assertTrue(programme.logo_file(key), f"pas de logo pour {key}")

    def test_the_seven_logos_together_stay_light_on_a_3g_network(self):
        self.assertLessEqual(sum(file.stat().st_size for file in self.files()) / 1024, LOGOS_BUDGET_KB)

    def test_a_wide_logo_and_a_tall_one_take_about_the_same_room_without_being_distorted(self):
        wide, tall = programme.display_size(1920, 367), programme.display_size(140, 180)

        self.assertLessEqual(wide[0], programme.LOGO_MAX_WIDTH)
        self.assertLessEqual(tall[1], programme.LOGO_MAX_HEIGHT)
        self.assertAlmostEqual(wide[0] / wide[1], 1920 / 367, delta=0.2)
        self.assertAlmostEqual(tall[0] / tall[1], 140 / 180, delta=0.03)
        self.assertLess(abs(wide[0] * wide[1] - programme.LOGO_AREA) / programme.LOGO_AREA, 0.05)

    def test_the_source_of_each_logo_is_written_next_to_the_files(self):
        note = (self.files()[0].parent / "SOURCES.md").read_text(encoding="utf-8")

        for file in self.files():
            self.assertIn(f"`{file.name}`", note)
        self.assertIn("appartiennent à leurs organisations", note)
        self.assertEqual(note.count("https://"), len(PARTNER_KEYS))


class SignInPageTests(TestCase):
    def page(self) -> str:
        response = self.client.get("/connexion/")
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_the_page_names_the_regions_where_the_programme_works(self):
        html = self.page()

        self.assertIn("Régions de mise en œuvre", html)
        self.assertIn("Extrême-Nord, Adamaoua et Est", html)

    def test_the_page_gives_the_free_line_for_complaints_and_suggestions(self):
        html = self.page()

        self.assertIn("Une plainte, une suggestion&nbsp;? Appelez le numéro vert du PAM", html)
        self.assertIn('<a href="tel:8099">8099</a> (appel gratuit)', html)

    def test_the_regions_of_the_page_are_those_of_the_plans(self):
        self.assertIs(constants.PROJECT_REGIONS, programme.PROJECT_REGIONS)

    def test_the_page_no_longer_lists_sub_offices_a_lead_agency_or_who_owns_the_data(self):
        html = self.page()

        for gone in ("sous-bureaux", "chef de file", "garde la main", "Formulaires Kobo", "auth-facts"):
            self.assertNotIn(gone, html)

    def test_partners_come_government_first_then_agencies_in_alphabetical_order_then_the_donor(self):
        html = self.page()

        band = html[html.index('<section class="partners"'):]
        positions = [band.index(f"partenaires/{key}.") for key in PARTNER_KEYS]
        self.assertEqual(positions, sorted(positions))

    def test_the_band_says_who_implements_and_who_funds(self):
        html = self.page()

        band = html[html.index('<section class="partners"'):]
        self.assertLess(band.index("Mise en œuvre"), band.index("partenaires/cameroun."))
        self.assertLess(band.index("partenaires/unep."), band.index("Financement"))
        self.assertLess(band.index("Financement"), band.index("partenaires/joint-sdg-fund."))

    def test_a_partner_without_a_logo_file_shows_its_short_name_and_carries_its_full_name(self):
        with mock.patch.object(programme, "logo_file", lambda key: ""):
            html = self.page()

        self.assertIn('<abbr class="partner-name" title="Programme alimentaire mondial">PAM</abbr>', html)
        self.assertIn('<span class="partner-name">République du Cameroun</span>', html)

    def test_every_partner_shows_its_logo_with_its_full_name_and_its_size(self):
        html = self.page()

        band = html[html.index('<section class="partners"'):]
        self.assertEqual(band.count("<img "), len(PARTNER_KEYS))
        self.assertNotIn("partner-name", band)
        self.assertRegex(band, r'<img src="/static/partenaires/pam\.[^"]*png" alt="Programme alimentaire mondial" '
                               r'width="\d+" height="\d+" loading="lazy" decoding="async">')
        self.assertIn('alt="République du Cameroun"', band)
        self.assertIn('alt="Joint SDG Fund"', band)

    def test_a_partner_with_a_logo_file_shows_its_logo_with_its_full_name_as_alternative_text(self):
        with mock.patch.object(programme, "logo_file", lambda key: "partenaires/pam.svg" if key == "pam" else ""):
            html = self.page()

        self.assertIn('<img src="/static/partenaires/pam.svg" alt="Programme alimentaire mondial"', html)
        self.assertNotIn(">PAM</abbr>", html)
        self.assertIn(">FAO</abbr>", html)

    def test_a_logo_is_looked_for_as_svg_then_webp_then_png(self):
        found = {"partenaires/fao.webp": "x", "partenaires/fao.png": "x", "partenaires/onudi.png": "x"}
        programme.logo_file.cache_clear()
        self.addCleanup(programme.logo_file.cache_clear)
        with mock.patch.object(programme.finders, "find", found.get):
            self.assertEqual(programme.logo_file("fao"), "partenaires/fao.webp")
            self.assertEqual(programme.logo_file("onudi"), "partenaires/onudi.png")
            self.assertEqual(programme.logo_file("uncdf"), "")


class FeedbackLineInTheAppTests(TestCase):
    """Une coopérative connectée ne revoit pas la page de connexion : le numéro vert est aussi dans « Plus »."""

    def test_a_cooperative_finds_the_free_line_in_its_more_page(self):
        from core import permissions as perms
        from kobo.tests.test_kobo import make_user
        from plans.tests import factories

        self.client.force_login(make_user("6 77 00 11 22", perms.COOPERATIVE, cooperative=factories.cooperative()))
        response = self.client.get("/ma-cooperative/plus/")

        self.assertContains(response, '<a href="tel:8099">8099</a> (appel gratuit)')


class ExpiredFormTests(TestCase):
    """Un formulaire resté ouvert trop longtemps, ou envoyé après une connexion faite dans un autre onglet."""

    def test_an_expired_form_gets_a_plain_page_that_leads_back_to_the_sign_in_page(self):
        from django.test import Client

        response = Client(enforce_csrf_checks=True).post("/connexion/", {"username": "x", "password": "y"})

        self.assertEqual(response.status_code, 403)
        html = response.content.decode()
        self.assertIn("La page a expiré", html)
        self.assertIn('href="/connexion/"', html)
        self.assertNotIn("CSRF", html)

    def test_someone_already_signed_in_is_sent_back_to_the_home_page(self):
        from django.contrib.auth.models import User
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(User.objects.create_user("deja.connecte"))

        response = client.post("/connexion/", {"username": "x", "password": "y"})

        self.assertEqual(response.status_code, 403)
        html = response.content.decode()
        self.assertIn("Vous êtes déjà connecté", html)
        self.assertIn("Retour à l'accueil", html)
