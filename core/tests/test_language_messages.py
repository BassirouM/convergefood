"""Les messages suivent la langue choisie, sauf deux choses qui ont leur propre règle.

- Le courriel du code part dans la langue gardée par le compte, quelle que soit la langue de la page qui l'a demandé.
- Ce que la plateforme envoie à Kobo reste en français : les formulaires Kobo et leurs réponses sont en français.
"""
from datetime import datetime, timezone

from django.conf import settings
from django.core import mail
from django.test import SimpleTestCase
from django.utils import translation

from core.tests.test_codes import CodeTestCase, account
from plans import declarations
from plans.models import ProgressDeclaration
from plans.tests.test_declarations import DeclarationTestCase, commitment
from registry import services as sheet

NBSP = "\u00a0"


class CodeMailLanguageTests(CodeTestCase):
    def test_an_account_kept_in_english_gets_its_code_in_english(self):
        member = account("membre.esp")
        member.profile.language = "en"
        member.profile.save(update_fields=["language"])

        self.ask_by_mail("membre.esp")

        message = mail.outbox[0]
        self.assertEqual(message.subject, "Your ConvergeFood code")
        self.assertIn("Here is your ConvergeFood code: ", message.body)
        self.assertNotIn("Voici votre code", message.body)

    def test_a_french_account_gets_it_in_french_even_from_an_english_page(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"

        page = self.ask_by_mail("membre.esp")

        self.assertEqual(page.headers["Content-Language"], "en")
        message = mail.outbox[0]
        self.assertEqual(message.subject, "Votre code pour ConvergeFood")
        self.assertIn(f"Voici votre code ConvergeFood{NBSP}: ", message.body)


class RegionNameTests(SimpleTestCase):
    def test_the_cooperative_sheet_names_the_region_in_the_page_language(self):
        region = next(field for field in sheet.FIELDS if field.key == "region")

        with translation.override("en"):
            english = sheet.display(region, "Extrême-Nord")
        with translation.override("fr"):
            french = sheet.display(region, "Extrême-Nord")

        self.assertEqual((english, french), ("Far North", "Extrême-Nord"))


class DeclarationLanguageTests(DeclarationTestCase):
    def test_the_reason_not_to_declare_follows_the_language(self):
        finished = commitment("ESP-01")

        with translation.override("en"):
            english = declarations.blocked_reason(finished)
        with translation.override("fr"):
            french = declarations.blocked_reason(finished)

        self.assertEqual(english, "This commitment is already achieved: nothing to declare.")
        self.assertEqual(french, f"Cet engagement est déjà réalisé{NBSP}: rien à déclarer.")

    def test_what_goes_to_kobo_stays_in_french_from_an_english_page(self):
        pending = self.waiting()
        ProgressDeclaration.objects.filter(pk=pending.pk).update(
            declared_at=datetime(2027, 4, 17, 23, 30, tzinfo=timezone.utc))  # 0 h 30 le 18 avril à Douala
        pending.refresh_from_db()

        with translation.override("en"):
            comment = declarations.kobo_fields(pending)["commentaire"]

        self.assertTrue(
            comment.startswith("Déclaration de la coopérative du 18 avril 2027, vérifiée par la coordination."), comment)
