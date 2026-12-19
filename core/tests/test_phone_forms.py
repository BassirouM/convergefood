"""Formulaires faits pour le téléphone : le bon clavier s'ouvre, l'identifiant n'est pas « corrigé »."""
import re

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup


def account(username):
    return get_user_model().objects.get(username=username)


def input_tag(html: str, name: str) -> str:
    match = re.search(r'<input[^>]*name="%s"[^>]*>' % re.escape(name), html)
    assert match, f"champ « {name} » absent"
    return match.group(0)


@override_settings(DEMO_MODE=True)
class PhoneKeyboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_phone_keyboard_leaves_the_username_as_typed(self):
        tag = input_tag(self.client.get("/connexion/").content.decode(), "username")

        for attribute in ('autocapitalize="none"', 'autocorrect="off"', 'spellcheck="false"'):
            self.assertIn(attribute, tag)

    def test_the_sheet_opens_a_number_keyboard_for_numbers(self):
        from registry.models import SheetUpdate

        SheetUpdate.objects.filter(status=SheetUpdate.PENDING).delete()  # sinon la fiche attend l'agent et ne s'ouvre pas
        self.client.force_login(account("coop.esp"))

        page = self.client.get("/ma-cooperative/fiche/").content.decode()

        for name in ("members", "women_members", "young_members"):
            self.assertIn('inputmode="numeric"', input_tag(page, name))
        for name in ("area_ha", "storage_t"):
            self.assertIn('inputmode="decimal"', input_tag(page, name))

    def test_a_surface_with_a_comma_is_still_accepted(self):
        from registry.forms import SheetForm

        form = SheetForm(data={"members": "120", "women_members": "60", "young_members": "30", "area_ha": "6,5",
                               "storage_t": "12,5"})

        form.is_valid()
        self.assertNotIn("area_ha", form.errors)
        self.assertNotIn("storage_t", form.errors)
