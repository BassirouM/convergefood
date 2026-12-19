"""Courriel du lundi (objet, contenu, envoi par fichier, commande, démonstration, page /demo/courriels/)."""
import email
import html
import shutil
import tempfile
from datetime import datetime
from email import policy
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils.html import strip_tags

from core.dates import DOUALA
from core.testing import close_response
from core.demo import run_demo_setup
from digest.services import build_weekly_digest, send_weekly_digest, subject_for, weekly_subject
from plans.models import Commitment

# Le sous-bureau de Maroua, les quatre agences du projet et l'administrateur des contenus FAO reçoivent le courriel
# du lundi.
AGENCIES = ["agence.fao", "agence.onudi", "agence.uncdf", "agence.unep", "admin.fao", "minader"]
RECIPIENTS = 1 + len(AGENCIES)

MEDIA = tempfile.mkdtemp(prefix="cf-digest-media-")
MONDAY_7AM = datetime(2027, 4, 19, 7, 0, tzinfo=DOUALA)
SUBJECT = "Engagements en retard : 6 dans 5 coopératives"
OTHER_LATE = ["ENT-03", "ESP-04", "PRG-04", "AVE-03", "SOL-02"]


def text_of(markup: str) -> str:
    return " ".join(html.unescape(strip_tags(markup)).split())


def read_eml(path: Path):
    return email.message_from_bytes(path.read_bytes(), policy=policy.default)


class SubjectTests(SimpleTestCase):
    def test_plural_singular_and_none(self):
        self.assertEqual(subject_for(6, 5), SUBJECT)
        self.assertEqual(subject_for(2, 1), "Engagements en retard : 2 dans 1 coopérative")
        self.assertEqual(subject_for(1, 1), "1 engagement en retard dans 1 coopérative")
        self.assertEqual(subject_for(0, 0), "Aucun engagement en retard cette semaine")


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, KOBO_MODE="mock")
class DigestTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.outbox_dir = tempfile.mkdtemp(prefix="cf-courriels-")
        self.addCleanup(shutil.rmtree, self.outbox_dir, ignore_errors=True)

    def login(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    # --- contenu ---------------------------------------------------------------------------------

    def test_subject_of_the_demo_week(self):
        self.assertEqual(weekly_subject(), SUBJECT)
        self.assertEqual(build_weekly_digest(MONDAY_7AM).subject, SUBJECT)

    def test_html_lists_the_late_commitments_and_the_cooperatives_without_visit(self):
        digest = build_weekly_digest(MONDAY_7AM)
        text = text_of(digest.html)
        for fragment in ("Extrême-Nord, semaine du 19 avril 2027.", "6 engagements en retard",
                         "2 coopératives sans visite depuis plus de 30 jours",
                         "Ouvrir un compte d'épargne", "Construire un abri pour les bidons de lait",
                         "Tenir l'assemblée générale et afficher le compte rendu",
                         "Tester l'humidité de chaque lot de paddy", "Former 20 membres au tri du paddy",
                         "Vacciner toutes les poules pondeuses", "35 j", "14 j", "10 j", "7 j",
                         "Avenir, Kousseri : dernière visite le 2 mars",
                         "Solidarité, Maroua 1er : dernière visite le 1er mars",
                         "Ouvrir le tableau de bord", "Envoyé chaque lundi par le tableau de bord ConvergeFood."):
            self.assertIn(fragment, text)
        self.assertEqual(text.count("19 j"), 2)
        self.assertIn(f'href="{settings.SITE_URL}/tableau-de-bord/"', digest.html)
        self.assertIn("style=", digest.html)  # styles en ligne, pour les messageries

    def test_text_version(self):
        text = build_weekly_digest(MONDAY_7AM).text
        flat = " ".join(text.split())
        self.assertIn("Extrême-Nord, semaine du 19 avril 2027.", flat)
        self.assertIn("Ouvrir un compte d'épargne", text)
        self.assertIn("Avenir, Kousseri : dernière visite le 2 mars", flat)
        self.assertIn(f"{settings.SITE_URL}/tableau-de-bord/", text)
        self.assertNotIn("<", text)

    def test_singular_forms(self):
        Commitment.objects.filter(code__in=OTHER_LATE).delete()
        digest = build_weekly_digest(MONDAY_7AM)
        self.assertEqual(digest.subject, "1 engagement en retard dans 1 coopérative")
        self.assertIn("1 engagement en retard", text_of(digest.html))

    def test_week_without_late_commitment(self):
        Commitment.objects.filter(code__in=OTHER_LATE + ["AVE-06"]).delete()
        digest = build_weekly_digest(MONDAY_7AM)
        self.assertEqual(digest.subject, "Aucun engagement en retard cette semaine")
        self.assertIn("Aucun engagement en retard cette semaine.", text_of(digest.html))
        self.assertIn("0 engagement en retard", text_of(digest.html))

    # --- destinataires et envoi --------------------------------------------------------------------

    def test_recipients_are_follow_up_and_agency_accounts_with_an_address(self):
        recipients = build_weekly_digest(MONDAY_7AM).recipients
        self.assertEqual(len(recipients), RECIPIENTS)
        self.assertIn("suivi.maroua@example.org", recipients[-1])
        get_user_model().objects.filter(username__in=["suivi.maroua", *AGENCIES]).update(email="")
        self.assertEqual(build_weekly_digest(MONDAY_7AM).recipients, [])
        self.assertEqual(send_weekly_digest(MONDAY_7AM), 0)

    def test_send_writes_an_eml_file_in_the_emails_folder(self):
        with self.settings(EMAIL_BACKEND="digest.mail.FileEmailBackend", EMAIL_FILE_PATH=self.outbox_dir):
            sent = send_weekly_digest(MONDAY_7AM)
        self.assertEqual(sent, RECIPIENTS)
        files = sorted(Path(self.outbox_dir).glob("*.eml"))
        self.assertEqual(len(files), RECIPIENTS)
        self.assertTrue(all(file.name.startswith("20270419-070000-") for file in files))
        message = read_eml(Path(self.outbox_dir) / "20270419-070000-suivi.maroua.eml")
        self.assertEqual(message["Subject"], SUBJECT)
        self.assertIn("suivi.maroua@example.org", message["To"])
        self.assertIn("Tableau de bord ConvergeFood <no-reply@example.org>", message["From"])
        self.assertEqual(message["Date"].datetime, MONDAY_7AM)
        body = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("dernière visite le 2 mars", text_of(body))

    def test_command_sends_the_digest_of_the_given_date(self):
        out = StringIO()
        call_command("send_weekly_digest", date="2027-04-19", stdout=out)
        self.assertEqual(len(mail.outbox), RECIPIENTS)
        self.assertEqual(mail.outbox[0].subject, SUBJECT)
        self.assertIn(f"{RECIPIENTS} courriels envoyés", out.getvalue())

    def test_command_rejects_a_wrong_date(self):
        with self.assertRaises(CommandError):
            call_command("send_weekly_digest", date="19/04/2027")

    def test_demo_setup_sends_the_email_of_monday_19_april_at_7(self):
        lines = run_demo_setup()
        self.assertEqual(len(mail.outbox), RECIPIENTS)
        self.assertEqual(mail.outbox[0].subject, SUBJECT)
        self.assertEqual(email.utils.parsedate_to_datetime(mail.outbox[0].extra_headers["Date"]), MONDAY_7AM)
        self.assertTrue(any("Courriel du lundi" in line for line in lines))

    # --- page de démonstration ---------------------------------------------------------------------

    def test_demo_page_lists_and_shows_the_email(self):
        with self.settings(EMAIL_BACKEND="digest.mail.FileEmailBackend", EMAIL_FILE_PATH=self.outbox_dir):
            send_weekly_digest(MONDAY_7AM)
            self.login("suivi.maroua")
            response = self.client.get("/demo/courriels/")
            self.assertEqual(response.status_code, 200)
            name = next(Path(self.outbox_dir).glob("*.eml")).name
            download = self.client.get(f"/demo/courriels/?f={name}&format=eml")
            self.addCleanup(close_response, download)  # sinon Windows garde le fichier ouvert et son dossier reste
            missing = self.client.get("/demo/courriels/?f=../../.env")
        self.assertContains(response, SUBJECT)
        self.assertContains(response, "lundi 19 avril, 7 h 00")
        self.assertContains(response, "Sous-bureau de Maroua")
        self.assertContains(response, "<iframe")
        self.assertContains(response, "sandbox=")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Content-Type"], "message/rfc822")
        self.assertIn("attachment", download["Content-Disposition"])
        self.assertEqual(missing.status_code, 404)

    def test_send_now_from_the_demo_page(self):
        with self.settings(EMAIL_BACKEND="digest.mail.FileEmailBackend", EMAIL_FILE_PATH=self.outbox_dir):
            self.login("lecteur")
            refused = self.client.post("/demo/courriels/envoyer/")
            self.login("suivi.maroua")
            response = self.client.post("/demo/courriels/envoyer/")
        self.assertEqual(refused.status_code, 403)
        self.assertRedirects(response, "/demo/courriels/", fetch_redirect_response=False)
        self.assertEqual(len(list(Path(self.outbox_dir).glob("*.eml"))), RECIPIENTS)

    def test_demo_page_rights(self):
        for username, expected in (("lecteur", 200), ("admin", 200), ("agent.b", 403), ("coop.esp", 403)):
            with self.subTest(username=username), self.settings(EMAIL_FILE_PATH=self.outbox_dir):
                self.login(username)
                self.assertEqual(self.client.get("/demo/courriels/").status_code, expected)

    def test_demo_page_is_hidden_outside_demo_mode(self):
        self.login("suivi.maroua")
        with self.settings(DEMO_MODE=False):
            self.assertEqual(self.client.get("/demo/courriels/").status_code, 404)
