"""Kobo au centre : synchronisation, API simulée, sources HTTP, formulaire simulé, réception en direct, validation."""
import json
import shutil
import tempfile
from pathlib import Path
from datetime import date
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from core.models import UserProfile
from core.testing import close_response
from kobo.demo import load_demo_submissions
from kobo.mock_api import DEFAULT_MOCK_TOKEN
from kobo.models import KoboExchange, MockSubmission
from kobo.parsing import SubmissionError, parse_decimal
from kobo.registry import get_form
from kobo.simulation import create_mock_submission
from kobo.sync import run_sync, sync_summary
from kobo.validation import set_followup_validation
from plans.importer import apply_plan_workbook
from plans.models import Commitment, Cooperative, FollowUp, Partner
from plans.services import cooperative_progress

MEDIA = tempfile.mkdtemp(prefix="cf-tests-")


def load_plans():
    with open(settings.DEMO_DATA_DIR / "plans_engagement_demo.xlsx", "rb") as handle:
        assert apply_plan_workbook(handle).ok


def make_user(username, role, partner=None, cooperative=None, kobo_username=""):
    user = get_user_model().objects.create_user(username, password="x")
    UserProfile.objects.create(user=user, role=role, partner=partner, cooperative=cooperative, kobo_username=kobo_username)
    return user


def tiny_png():
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (0, 158, 219)).save(buffer, format="PNG")
    return SimpleUploadedFile("preuve.png", buffer.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock")
class SyncTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_demo_submissions()

    def test_first_sync_creates_297_and_second_changes_nothing(self):
        first = run_sync()
        self.assertEqual((first.received, first.created, first.updated, first.error_count), (297, 297, 0, 0))
        self.assertEqual(FollowUp.objects.count(), 297)
        second = run_sync()
        self.assertEqual((second.created, second.updated, second.unchanged), (0, 0, 297))
        self.assertEqual(sync_summary(second), "297 reçues, 0 nouvelle, 0 modifiée, 0 erreur")

    def test_modified_submission_is_updated(self):
        run_sync()
        row = MockSubmission.objects.get(kobo_id=41730288)
        row.payload = {**row.payload, "commentaire": "Livraison de 5 t."}
        row.save()
        run = run_sync()
        self.assertEqual((run.created, run.updated), (0, 1))
        self.assertEqual(FollowUp.objects.get(kobo_id=41730288).comment, "Livraison de 5 t.")

    def test_unknown_commitment_is_listed_and_others_are_imported(self):
        payload = {**MockSubmission.objects.get(kobo_id=41730001).payload, "_id": 41730312, "engagement": "XXX-99"}
        MockSubmission.objects.create(kobo_id=41730312, asset_uid=get_form("suivi").mock_uid, payload=payload)
        run = run_sync()
        self.assertEqual(run.errors, ["Soumission 41730312 : engagement inconnu XXX-99"])
        self.assertEqual(run.created, 297)

    def test_espoir_values_photos_and_minimised_copy(self):
        run_sync()
        last = FollowUp.objects.get(kobo_id=41730288)
        self.assertEqual(last.value, Decimal("6.5"))
        self.assertTrue(last.photo.name.startswith("preuves/41730288_bon_livraison"))
        self.assertNotIn("_geolocation", last.raw)
        self.assertNotIn("start", last.raw)
        self.assertEqual(cooperative_progress(Cooperative.objects.get(code="ESP")), (3, 8, 38))
        self.assertTrue(KoboExchange.objects.filter(direction=KoboExchange.READ).exists())

    def test_a_heavy_proof_photo_is_reduced_and_gets_a_thumbnail(self):
        """Un téléphone envoie des photos de plusieurs mégaoctets, avec la position GPS : la plateforme garde
        une copie réduite, sans métadonnées, et une vignette pour les listes."""
        import io

        from django.conf import settings
        from PIL import Image

        from kobo.sync import apply_followup

        folder = Path(settings.MEDIA_ROOT) / "kobo-simule"
        folder.mkdir(parents=True, exist_ok=True)
        exif = Image.Exif()
        exif[0x8825] = {1: "N", 2: (10.0, 35.0, 0.0), 3: "E", 4: (14.0, 19.0, 0.0)}
        buffer = io.BytesIO()
        Image.new("RGB", (4000, 3000), (120, 140, 90)).save(buffer, "JPEG", exif=exif)
        (folder / "magasin.jpg").write_bytes(buffer.getvalue())
        payload = {
            "_id": 41739001, "_uuid": "essai-photo", "engagement": "ESP-01", "etat": "en_cours",
            "date_visite": "2027-04-12", "photo": "magasin.jpg",
            "_attachments": [{"download_url": "kobo-simule/magasin.jpg", "filename": "essai/magasin.jpg",
                              "question_xpath": "photo"}],
        }

        apply_followup(payload)

        followup = FollowUp.objects.get(kobo_id=41739001)
        with Image.open(followup.photo.path) as photo:
            self.assertEqual((photo.format, photo.size), ("JPEG", (1280, 960)))
            self.assertEqual(dict(photo.getexif()), {})
        self.assertTrue(followup.photo.name.startswith("preuves/41739001_magasin"))
        with Image.open(followup.photo_thumb.path) as thumb:
            self.assertEqual((thumb.format, thumb.size), ("WEBP", (240, 180)))
        self.assertTrue(followup.photo_thumb.name.startswith("preuves/vignettes/41739001_magasin"))
        self.assertLess(followup.photo_thumb.size, 10 * 1024)

    def test_a_replaced_or_removed_photo_does_not_stay_on_disk(self):
        from kobo.sync import apply_followup

        run_sync()
        followup = FollowUp.objects.get(kobo_id=41730288)
        first = Path(followup.photo.path), Path(followup.photo_thumb.path)
        payload = dict(followup.raw, _id=41730288, _attachments=[], photo="", commentaire="Photo retirée dans Kobo.")

        apply_followup(payload)

        followup.refresh_from_db()
        self.assertFalse(followup.photo or followup.photo_thumb)
        self.assertFalse(first[0].exists() or first[1].exists())

    def test_the_thumbnail_is_shown_in_lists_and_follows_the_rights_of_the_photo(self):
        run_sync()
        followup = FollowUp.objects.get(kobo_id=41730288)
        self.assertTrue(followup.photo_thumb)
        from django.contrib.auth import get_user_model

        from core.demo import create_demo_accounts

        create_demo_accounts()
        users = get_user_model().objects
        self.client.force_login(users.get(username="coop.esp"))
        page = self.client.get("/ma-cooperative/plan/")
        self.assertContains(page, followup.photo_thumb.url)
        served = self.client.get(followup.photo_thumb.url)
        self.assertEqual((served.status_code, served["Content-Type"]), (200, "image/webp"))
        close_response(served)
        self.client.force_login(users.get(username="coop.ave"))
        self.assertEqual(self.client.get(followup.photo_thumb.url).status_code, 404)

    def test_parse_decimal(self):
        self.assertEqual(parse_decimal("6,5"), Decimal("6.5"))
        self.assertEqual(parse_decimal("6.5"), Decimal("6.5"))
        self.assertIsNone(parse_decimal(None))
        self.assertIsNone(parse_decimal(""))
        with self.assertRaises(SubmissionError):
            parse_decimal("six")

    def test_validation_is_written_back_to_kobo_and_kept_after_sync(self):
        run_sync()
        suivi = make_user("suivi.test", "suivi")
        followup = FollowUp.objects.get(kobo_id=41730288)
        set_followup_validation(suivi, followup, "approved")
        stored = MockSubmission.objects.get(kobo_id=41730288).payload["_validation_status"]
        self.assertEqual(stored["uid"], "validation_status_approved")
        self.assertEqual(stored["by_whom"], "suivi.test")
        self.assertEqual(run_sync().updated, 0)
        self.assertEqual(FollowUp.objects.get(kobo_id=41730288).validation_status, "approved")
        self.assertTrue(KoboExchange.objects.filter(direction=KoboExchange.WRITE).exists())

    def test_refused_visit_no_longer_counts(self):
        run_sync()
        suivi = make_user("suivi.test", "suivi")
        done = FollowUp.objects.filter(commitment__code="ESP-01", state="realise").latest("visit_date")
        set_followup_validation(suivi, done, "not_approved")
        self.assertEqual(cooperative_progress(Cooperative.objects.get(code="ESP"))[0], 2)

    def test_validation_made_directly_in_kobo_comes_back(self):
        run_sync()
        row = MockSubmission.objects.get(kobo_id=41730001)
        row.payload = {**row.payload, "_validation_status": {"timestamp": 1776582000, "uid": "validation_status_on_hold",
                                                             "by_whom": "pam.maroua", "color": "#0000ff", "label": "On Hold"}}
        row.save()
        self.assertEqual(run_sync().updated, 1)
        self.assertEqual(FollowUp.objects.get(kobo_id=41730001).validation_status, "on_hold")


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True)
class MockApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_demo_submissions()

    def setUp(self):
        self.url = f"/kobo-mock/api/v2/assets/{get_form('suivi').mock_uid}/data/"

    def test_token_is_required(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.get(self.url, headers={"Authorization": "Token faux"}).status_code, 401)

    def test_pagination_like_kobo(self):
        response = self.client.get(self.url, {"format": "json", "limit": 100, "start": 0},
                                   headers={"Authorization": f"Token {settings.KOBO_MOCK_TOKEN}"})
        data = response.json()
        self.assertEqual(data["count"], 297)
        self.assertEqual(len(data["results"]), 100)
        self.assertIn("start=100", data["next"])
        self.assertIsNone(data["previous"])

    def test_validation_status_endpoint(self):
        response = self.client.patch(
            f"/kobo-mock/api/v2/assets/{get_form('suivi').mock_uid}/data/41730001/validation_status/",
            data=json.dumps({"validation_status.uid": "validation_status_approved"}), content_type="application/json",
            headers={"Authorization": f"Token {settings.KOBO_MOCK_TOKEN}"},
        )
        self.assertEqual(response.json()["uid"], "validation_status_approved")

    @override_settings(PUBLIC_MODE=True)
    def test_public_link_refuses_writes_and_the_default_token(self):
        headers = {"Authorization": f"Token {settings.KOBO_MOCK_TOKEN}"}
        response = self.client.patch(
            f"/kobo-mock/api/v2/assets/{get_form('suivi').mock_uid}/data/41730001/validation_status/",
            data=json.dumps({"validation_status.uid": "validation_status_approved"}), content_type="application/json",
            headers=headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(MockSubmission.objects.get(kobo_id=41730001).payload["_validation_status"], {})
        self.assertEqual(self.client.get(self.url, headers=headers).status_code, 403)

    @override_settings(PUBLIC_URL="https://demo.exemple.org", KOBO_MOCK_TOKEN=DEFAULT_MOCK_TOKEN)
    def test_hosted_demo_refuses_the_token_published_with_the_code(self):
        headers = {"Authorization": f"Token {DEFAULT_MOCK_TOKEN}"}

        self.assertEqual(self.client.get(self.url, headers=headers).status_code, 403)

    @override_settings(PUBLIC_URL="https://demo.exemple.org", KOBO_MOCK_TOKEN="jeton-propre-2027")
    def test_hosted_demo_reads_and_writes_with_its_own_token(self):
        headers = {"Authorization": "Token jeton-propre-2027"}

        self.assertEqual(self.client.get(self.url, headers=headers).status_code, 200)
        response = self.client.patch(
            f"/kobo-mock/api/v2/assets/{get_form('suivi').mock_uid}/data/41730001/validation_status/",
            data=json.dumps({"validation_status.uid": "validation_status_approved"}), content_type="application/json",
            headers=headers,
        )
        self.assertEqual(response.json()["uid"], "validation_status_approved")

    @override_settings(PUBLIC_MODE=True, KOBO_MOCK_TOKEN="jeton-propre-2027")
    def test_public_link_reads_only_with_its_own_token(self):
        headers = {"Authorization": "Token jeton-propre-2027"}
        self.assertEqual(self.client.get(self.url, headers=headers).status_code, 200)
        response = self.client.post(
            "/kobo-mock/api/v1/submissions", content_type="application/json", headers=headers,
            data=json.dumps({"id": "suivi_engagement", "submission": {"engagement": "ESP-04", "etat": "realise"}}),
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(MockSubmission.objects.filter(kobo_id=41730298).exists())


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True)
class SimulationAndPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_demo_submissions()
        run_sync()
        cls.suivi = make_user("suivi.test", "suivi")
        cls.agent_b = make_user("agent.test", "agent", partner=Partner.objects.get(code="B"), kobo_username="agent_b")
        cls.reader = make_user("lecteur.test", "lecteur")

    def test_simulation_creates_the_next_id_in_kobo_format(self):
        submission = create_mock_submission(self.agent_b, {
            "engagement": Commitment.objects.get(code="ESP-04"), "date_visite": date(2027, 4, 19),
            "etat": "realise", "valeur_atteinte": None, "commentaire": "Compte rendu affiché.",
        })
        self.assertEqual(submission.kobo_id, 41730298)
        payload = submission.payload
        self.assertEqual((payload["engagement"], payload["etat"], payload["_submitted_by"]), ("ESP-04", "realise", "agent_b"))
        self.assertNotIn("valeur_atteinte", payload)
        self.assertEqual(run_sync().created, 1)
        self.assertEqual(cooperative_progress(Cooperative.objects.get(code="ESP")), (4, 8, 50))

    def test_simulation_page_for_the_pam_then_result(self):
        self.client.force_login(self.suivi)
        page = self.client.get("/kobo/simulation/")
        self.assertContains(page, "Suivi d'un engagement")
        self.assertContains(page, "Formulaire Kobo (simulé)")
        self.assertContains(page, "Lumière")  # le PAM voit toutes les coopératives
        response = self.client.post("/kobo/simulation/", {
            "cooperative": "ESP", "engagement": "ESP-07", "date_visite": "2027-04-19", "etat": "en_cours",
            "valeur_atteinte": "7,5", "commentaire": "Nouvelle livraison.", "photo": tiny_png(),
        })
        self.assertRedirects(response, "/kobo/simulation/envoyee/41730298/")
        done = self.client.get(response["Location"])
        self.assertContains(done, "Soumission enregistrée dans Kobo (simulé). Synchronisez pour la voir dans le tableau de bord.")
        stored = MockSubmission.objects.get(kobo_id=41730298).payload
        self.assertEqual(stored["valeur_atteinte"], "7.5")
        self.assertEqual(stored["_attachments"][0]["question_xpath"], "photo")

    def test_an_agent_only_reads_and_does_not_fill_the_form(self):
        self.client.force_login(self.agent_b)
        self.assertEqual(self.client.get("/kobo/simulation/").status_code, 403)
        response = self.client.post("/kobo/simulation/", {
            "cooperative": "ESP", "engagement": "ESP-04", "date_visite": "2027-04-19", "etat": "realise",
        })
        self.assertEqual(response.status_code, 403)
        self.assertFalse(MockSubmission.objects.filter(kobo_id=41730298).exists())

    def test_future_visit_date_is_refused(self):
        self.client.force_login(self.suivi)
        response = self.client.post("/kobo/simulation/", {
            "cooperative": "ESP", "engagement": "ESP-04", "date_visite": "2027-04-20", "etat": "realise",
        })
        self.assertContains(response, "La date de la visite ne peut pas dépasser le 19")

    def test_only_the_pam_opens_a_sent_submission(self):
        submission = create_mock_submission(self.suivi, {
            "engagement": Commitment.objects.get(code="ESP-04"), "date_visite": date(2027, 4, 19),
            "etat": "realise", "valeur_atteinte": None, "commentaire": "",
        })
        for account, status in ((self.agent_b, 403), (self.reader, 403), (self.suivi, 200)):
            with self.subTest(username=account.username):
                self.client.force_login(account)
                self.assertEqual(self.client.get(f"/kobo/simulation/envoyee/{submission.kobo_id}/").status_code, status)

    def test_sync_page_rights_and_button(self):
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get("/synchronisation/").status_code, 403)
        self.client.force_login(self.suivi)
        page = self.client.get("/synchronisation/")
        self.assertContains(page, "297 reçues, 297 nouvelles, 0 modifiée, 0 erreur")
        self.assertContains(page, "Le programme garde la main sur ses données")
        response = self.client.post("/synchronisation/", follow=True)
        self.assertContains(response, "Synchronisation terminée.")
        self.assertContains(response, "297 reçues, 0 nouvelle, 0 modifiée, 0 erreur")

    def test_validation_page_and_action(self):
        self.client.force_login(self.suivi)
        self.assertContains(self.client.get("/kobo/validation/"), "Visites à valider")
        response = self.client.post("/kobo/validation/41730288/", {"statut": "approved"}, follow=True)
        self.assertContains(response, "Visite validée : le statut est enregistré dans Kobo.")
        self.client.force_login(self.agent_b)
        self.assertEqual(self.client.post("/kobo/validation/41730288/", {"statut": "approved"}).status_code, 403)


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", KOBO_WEBHOOK_TOKEN="secret-test")
class WebhookTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_demo_submissions()

    def setUp(self):
        self.payload = MockSubmission.objects.get(kobo_id=41730001).payload

    def post(self, payload, token="secret-test", form="suivi"):
        return self.client.post(f"/api/kobo/{form}/", data=json.dumps(payload), content_type="application/json",
                                headers={"Authorization": f"Token {token}"} if token else {})

    def test_token_required(self):
        self.assertEqual(self.post(self.payload, token="").status_code, 401)
        self.assertEqual(self.post(self.payload, token="faux").status_code, 401)

    def test_submission_is_applied_once(self):
        first = self.post(self.payload)
        self.assertEqual((first.status_code, first.json()["resultat"]), (201, "created"))
        self.assertTrue(FollowUp.objects.filter(kobo_id=41730001).exists())
        again = self.post(self.payload)
        self.assertEqual((again.status_code, again.json()["resultat"]), (200, "unchanged"))
        self.assertTrue(KoboExchange.objects.filter(direction=KoboExchange.RECEIVE).exists())

    def test_bad_submission_is_explained(self):
        response = self.post({**self.payload, "engagement": "XXX-99"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["erreur"], "Soumission 41730001 : engagement inconnu XXX-99")

    def test_unreadable_submission_id_is_refused(self):
        response = self.post({**self.payload, "_id": "abc"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(FollowUp.objects.exists())

    @override_settings(KOBO_WEBHOOK_TOKEN="")
    def test_disabled_without_token_setting(self):
        self.assertEqual(self.post(self.payload).status_code, 503)
