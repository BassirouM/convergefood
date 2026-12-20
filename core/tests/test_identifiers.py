"""L'identifiant d'un compte : un numéro de téléphone pour une coopérative, une adresse de courriel pour une agence
ou une institution. Ce qui est tapé à la connexion est ramené à la forme enregistrée."""
import secrets

from django.contrib.auth import get_user_model
from django.template import Context, Template
from django.test import SimpleTestCase, TestCase, override_settings

from core import codes, identifiers
from core import permissions as perms
from core.demo import run_demo_setup
from core.forms import AccessRequestForm
from core.forms_accounts import AccountForm, MemberForm
from plans.models import Cooperative, Partner

NUMBER = "+237699112233"
ADDRESS = "suivi@exemple.org"
NBSP = "\u00a0"


class PhoneNumberTests(SimpleTestCase):
    def test_every_usual_way_of_writing_a_number_gives_the_same_identifier(self):
        for typed in ("699112233", "6 99 11 22 33", "699-11-22-33", "699.11.22.33", "+237 699 11 22 33",
                      "00237699112233", "237699112233", " (+237) 6 99 11 22 33 "):
            with self.subTest(typed):
                self.assertEqual(identifiers.phone(typed), NUMBER)

    def test_a_landline_and_a_number_from_another_country_are_numbers_too(self):
        self.assertEqual(identifiers.phone("222 23 10 00"), "+237222231000")
        self.assertEqual(identifiers.phone("+33 6 12 34 56 78"), "+33612345678")
        self.assertEqual(identifiers.phone("0033612345678"), "+33612345678")

    def test_what_is_not_a_full_number_is_not_taken_for_one(self):
        for typed in ("", "69911223", "6991122334", "799112233", "+237 69911223", "+", "+237 6991122ab",
                      "coop.esp", ADDRESS, "٦٩٩١١٢٢٣٣", "6٩٩١١٢٢٣٣", "+237 6٩٩١١٢٢٣٣", "+33 6١٢٣٤٥٦٧٨"):
            with self.subTest(typed):
                self.assertEqual(identifiers.phone(typed), "")


class TypedIdentifierTests(SimpleTestCase):
    def test_a_number_takes_its_single_form(self):
        self.assertEqual(identifiers.normalize("6 99 11 22 33"), NUMBER)

    def test_an_address_is_put_in_lower_case(self):
        self.assertEqual(identifiers.normalize(" Suivi@Exemple.ORG "), ADDRESS)

    def test_a_name_chosen_in_the_past_is_left_as_typed(self):
        self.assertEqual(identifiers.normalize(" coop.esp "), "coop.esp")

    def test_an_address_must_be_complete_and_made_of_characters_an_identifier_accepts(self):
        self.assertEqual(identifiers.email("Suivi@Exemple.org"), ADDRESS)
        for typed in ("suivi@", "suivi", "su ivi@exemple.org", "o'neil@exemple.org", "a" * 150 + "@exemple.org"):
            with self.subTest(typed):
                self.assertEqual(identifiers.email(typed), "")

    def test_a_number_is_shown_the_way_people_say_it(self):
        self.assertEqual(identifiers.display(NUMBER), f"6{NBSP}99{NBSP}11{NBSP}22{NBSP}33")
        self.assertEqual(identifiers.display("+33612345678"), "+33612345678")
        self.assertEqual(identifiers.display("coop.esp"), "coop.esp")
        self.assertEqual(Template("{% load fr %}{{ value|identifiant }}").render(Context({"value": NUMBER})),
                         f"6{NBSP}99{NBSP}11{NBSP}22{NBSP}33")


class SignInTests(TestCase):
    def setUp(self):
        self.password = secrets.token_urlsafe(12)
        accounts = get_user_model().objects
        self.cooperative = accounts.create_user(NUMBER, password=self.password)
        self.agency = accounts.create_user(ADDRESS, password=self.password)

    def sign_in(self, identifier: str, password: str = ""):
        self.client.logout()
        return self.client.post("/connexion/", {"username": identifier, "password": password or self.password})

    def signed_in_account(self):
        return self.client.session.get("_auth_user_id")

    def test_a_cooperative_signs_in_with_its_number_however_it_is_typed(self):
        for typed in ("699112233", "6 99 11 22 33", "+237 699 11 22 33", "00237 699 11 22 33"):
            with self.subTest(typed):
                self.sign_in(typed)
                self.assertEqual(self.signed_in_account(), str(self.cooperative.pk))

    def test_an_agency_signs_in_with_its_address_whatever_the_capitals(self):
        self.sign_in("Suivi@Exemple.ORG")

        self.assertEqual(self.signed_in_account(), str(self.agency.pk))

    def test_wrong_passwords_count_together_for_every_way_of_writing_the_number(self):
        for typed in ("699112233", "6 99 11 22 33", "+237699112233", "00237699112233", "237 699 11 22 33"):
            self.sign_in(typed, "faux-" + secrets.token_hex(6))

        response = self.sign_in("699112233")

        self.assertContains(response, "Trop d&#x27;essais")
        self.assertIsNone(self.signed_in_account())

    def test_the_page_says_which_identifier_to_type(self):
        response = self.client.get("/connexion/")

        self.assertContains(response, "votre numéro de téléphone")
        self.assertContains(response, "votre adresse de courriel")

    def test_a_code_finds_the_account_however_its_identifier_is_typed(self):
        self.assertEqual(codes.find_account("6 99 11 22 33"), self.cooperative)
        self.assertEqual(codes.find_account("Suivi@Exemple.org"), self.agency)


@override_settings(DEMO_MODE=True, KOBO_MODE="mock")
class NewAccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)
        cls.esp = Cooperative.objects.get(code="ESP")
        cls.partner = Partner.objects.order_by("pk").first()

    def request(self, identifier: str) -> AccessRequestForm:
        password = secrets.token_urlsafe(12)
        return AccessRequestForm({"cooperative": self.esp.pk, "display_name": "Trésorerie", "username": identifier,
                                  "password1": password, "password2": password})

    def account(self, role: str, identifier: str, **details) -> AccountForm:
        return AccountForm({"role": role, "display_name": "Compte d'essai", "username": identifier, "email": "",
                            **details})

    def test_a_member_asks_for_access_with_a_number_kept_in_its_single_form(self):
        form = self.request("6 99 11 22 33")

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], NUMBER)

    def test_a_member_cannot_ask_for_access_with_a_name_an_address_or_half_a_number(self):
        for typed in ("tresorerie.esp", "tresorerie@exemple.org", "69911223"):
            with self.subTest(typed):
                form = self.request(typed)
                self.assertFalse(form.is_valid())
                self.assertIn("numéro de téléphone complet", str(form.errors["username"]))

    def test_a_number_that_already_has_an_account_is_refused_however_it_is_typed(self):
        get_user_model().objects.create_user(NUMBER)

        form = self.request("+237 699 11 22 33")

        self.assertFalse(form.is_valid())
        self.assertIn("a déjà un compte", str(form.errors["username"]))

    def test_the_cooperative_administrator_adds_a_member_by_phone_number(self):
        form = MemberForm({"display_name": "Secrétariat", "username": "677 00 11 22", "email": ""})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], "+237677001122")
        self.assertFalse(MemberForm({"display_name": "Secrétariat", "username": "secretariat.esp", "email": ""}).is_valid())

    def test_a_cooperative_account_needs_a_phone_number(self):
        for role in (perms.COOPERATIVE, perms.MEMBRE):
            with self.subTest(role):
                form = self.account(role, "membre@exemple.org", cooperative=self.esp.pk)
                self.assertFalse(form.is_valid())
                self.assertIn("numéro de téléphone", str(form.errors["username"]))

    def test_an_agency_account_needs_an_address_which_also_receives_its_codes(self):
        form = self.account(perms.AGENCY_ADMIN, "Contenus@FAO.exemple.org", organization="FAO")

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["username"], "contenus@fao.exemple.org")
        self.assertEqual(form.cleaned_data["email"], "contenus@fao.exemple.org")

        by_phone = self.account(perms.AGENCY_ADMIN, "699112233", organization="FAO")
        self.assertFalse(by_phone.is_valid())
        self.assertIn("adresse de courriel", str(by_phone.errors["username"]))

    def test_a_sub_office_and_a_reading_institution_use_an_address_too(self):
        self.assertTrue(self.account(perms.SUIVI, "bureau@exemple.org").is_valid())
        self.assertTrue(self.account(perms.LECTEUR, "lecture@minader.exemple.org", organization="MINADER").is_valid())
        self.assertFalse(self.account(perms.SUIVI, "699112233").is_valid())

    def test_a_field_agent_uses_a_number_or_an_address(self):
        for typed, kept in (("6 77 00 11 22", "+237677001122"), ("Agent@ong.exemple.org", "agent@ong.exemple.org")):
            with self.subTest(typed):
                form = self.account(perms.AGENT, typed, partner=self.partner.pk)
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["username"], kept)
