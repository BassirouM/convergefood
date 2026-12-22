"""Contrôle de production : un formulaire Kobo que le site a déposé lui-même compte comme relié.

Le site retient l'identifiant de chaque formulaire qu'il dépose dans Kobo (table `DeployedForm`) : rien à recopier
dans .env. Le contrôle ne réclame donc que les formulaires qui n'ont d'identifiant nulle part.
"""
from django.test import TestCase
from django.utils import timezone

from core import production
from kobo import registry
from kobo.models import DeployedForm

LIVE = dict(KOBO_MODE="live", KOBO_TOKEN="jeton", KOBO_ASSET_UID="", KOBO_ASSET_UID_STOCK="",
            KOBO_ASSET_UID_PRIX="", KOBO_ASSET_UID_SBCC="", KOBO_WEBHOOK_TOKEN="x" * 40)


def deploy(*keys: str) -> None:
    for key in keys:
        DeployedForm.objects.create(form=key, uid=f"a{key}", fingerprint="empreinte", sent_at=timezone.now())


class KoboCheckTests(TestCase):
    def test_forms_the_site_deployed_itself_need_nothing_in_env(self):
        with self.settings(**LIVE):
            deploy(*(form.key for form in registry.enabled_forms()))
            check = production.check_kobo()
        self.assertEqual(check.status, production.OK, check.text)
        self.assertIn("4 formulaires", check.text)

    def test_only_a_form_without_any_identifier_is_named(self):
        with self.settings(**LIVE):
            deploy("stock", "prix", "sbcc")
            check = production.check_kobo()
        self.assertEqual(check.status, production.WARN)
        self.assertIn("Suivi d'un engagement (KOBO_ASSET_UID)", check.text)
        self.assertNotIn("KOBO_ASSET_UID_STOCK", check.text)
        self.assertIn("Liaison Kobo", check.advice)

    def test_a_missing_kobo_key_is_named_first(self):
        with self.settings(**{**LIVE, "KOBO_TOKEN": ""}):
            deploy(*(form.key for form in registry.enabled_forms()))
            check = production.check_kobo()
        self.assertEqual(check.status, production.WARN)
        self.assertIn("KOBO_TOKEN", check.text)
