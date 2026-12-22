"""Courriel du lundi dans la langue de chaque destinataire : français par défaut, anglais pour un compte réglé en anglais."""
from datetime import datetime

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import translation

from core.dates import DOUALA
from core.demo import run_demo_setup
from digest.services import build_weekly_digest, send_weekly_digest

MONDAY_7AM = datetime(2027, 4, 19, 7, 0, tzinfo=DOUALA)
FRENCH_SUBJECT = "Engagements en retard : 6 dans 5 coopératives"
ENGLISH_SUBJECT = "Late commitments: 6 in 5 cooperatives"


@override_settings(DEMO_MODE=True, KOBO_MODE="mock")
class DigestLanguageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def _set_language(self, username: str, language: str) -> None:
        profile = get_user_model().objects.get(username=username).profile
        profile.language = language
        profile.save(update_fields=["language"])

    def _sent(self) -> dict[str, object]:
        mail.outbox = []
        send_weekly_digest(MONDAY_7AM)
        return {message.to[0]: message for message in mail.outbox}

    def test_everyone_gets_the_french_email_by_default(self):
        subjects = {message.subject for message in self._sent().values()}
        self.assertEqual(subjects, {FRENCH_SUBJECT})

    def test_an_account_set_to_english_gets_the_english_email(self):
        self._set_language("agence.fao", "en")
        sent = self._sent()
        english = [message for to, message in sent.items() if "agence.fao@" in to]
        french = [message for to, message in sent.items() if "agence.fao@" not in to]
        self.assertEqual(len(english), 1)
        self.assertEqual(english[0].subject, ENGLISH_SUBJECT)
        self.assertNotIn("Engagements en retard", english[0].body)
        self.assertTrue(french)
        self.assertTrue(all(message.subject == FRENCH_SUBJECT for message in french))

    def test_the_page_language_does_not_change_the_email(self):
        with translation.override("en"):
            digest = build_weekly_digest(MONDAY_7AM)
        self.assertEqual(digest.subject, FRENCH_SUBJECT)
