"""La liaison avec Kobo ou MoDa, par de vraies requêtes HTTP, dans les deux dialectes.

L'application parle ici à sa propre API Kobo simulée, servie par un vrai serveur HTTP local : lecture page après
page, validation écrite puis relue, saisie envoyée, photo téléchargée, pannes expliquées.
"""
import io
import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import LiveServerTestCase, SimpleTestCase, TestCase, override_settings
from PIL import Image

from core import dates
from core import permissions as perms
from kobo import http as kobo_http
from kobo import sync as kobo_sync
from kobo.check import run_check
from kobo.demo import FOLLOWUP_FILE, store_submissions
from kobo.entries import SENT, record_entry
from kobo.models import KoboExchange, MockSubmission, SentEntry
from kobo.registry import get_form
from kobo.formats import NBSP, KoboError, submissions_label
from kobo.simulation import build_payload
from kobo.sources import MockKobo, close_kobo, get_kobo
from kobo.sync import apply_one, run_sync
from kobo.tests.scripted import ScriptedServer, json_answer
from kobo.tests.test_kobo import load_plans, make_user
from kobo.validation import set_followup_validation
from plans.constants import APPROVED, REFUSED
from plans.models import FollowUp
from core.review import PUBLISHED
from sbcc.models import THEMES, SbccMessage
from stock.models import IN, IN_REASONS, StockItem, StockMovement

MEDIA = tempfile.mkdtemp(prefix="cf-liaison-")
VISITS, PHOTOS = 19, 4  # les visites de la coopérative Espoir dans les données de démonstration
PAGE = 8  # trois pages : 8, 8 et 3 visites
PHOTO_VISIT = 41730288  # une de ces visites, avec un bon de livraison en photo


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def small_jpeg() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), (0, 158, 219)).save(buffer, "JPEG")
    return buffer.getvalue()


def load_espoir_visits() -> None:
    data = json.loads((Path(settings.DEMO_DATA_DIR) / FOLLOWUP_FILE).read_text(encoding="utf-8"))
    store_submissions(get_form("suivi"), [row for row in data["results"] if row["cooperative"] == "ESP"])


LIAISON = {"MEDIA_ROOT": MEDIA, "DEMO_MODE": True, "KOBO_MODE": "live", "KOBO_RETRY_BACKOFF": 0, "KOBO_PAGE_SIZE": PAGE}


def without_messages(form) -> list[str]:
    """Les questions d'un formulaire déposé sans la question « messages »."""
    return [name for name in form.fields if name != "messages"]


class LiveKobo:
    """Montage commun : l'application parle par HTTP à son Kobo simulé. `api` et `form_id` changent avec le dialecte."""

    api = ""
    submission_path = ""  # adresse d'envoi des saisies ; vide = celle que le dialecte déduit de KOBO_URL
    kobo_reviewer = ""  # le compte que Kobo donne pour une validation faite chez lui
    host = "127.0.0.1"  # « localhost » essaie d'abord l'IPv6 sous Windows : une seconde perdue par connexion

    def form_id(self, key: str) -> str:
        raise NotImplementedError

    def setUp(self):
        super().setUp()
        base = f"{self.live_server_url}/kobo-mock"
        self.enterContext(self.settings(
            KOBO_API=self.api, KOBO_URL=base, KOBO_TOKEN=settings.KOBO_MOCK_TOKEN,
            KOBO_SUBMISSION_URL=f"{base}{self.submission_path}" if self.submission_path else "",
            KOBO_ASSET_UID=self.form_id("suivi"), KOBO_ASSET_UID_STOCK=self.form_id("stock"),
            KOBO_ASSET_UID_PRIX=self.form_id("prix"), KOBO_ASSET_UID_SBCC=self.form_id("sbcc"),
        ))
        load_plans()
        load_espoir_visits()
        self.user = make_user("suivi.essai", perms.SUIVI)
        self.addCleanup(close_kobo)  # avant l'arrêt du serveur d'essai, qui attendrait sinon la fin de la connexion


class KoboToolboxDialect:
    api = "kobotoolbox"
    submission_path = "/submission"
    kobo_reviewer = "controle.kobo"

    def form_id(self, key: str) -> str:
        return get_form(key).mock_uid


class OnaDialect:
    api = "ona"

    def form_id(self, key: str) -> str:
        return str(get_form(key).mock_form_id)


class LiaisonCases(LiveKobo):
    """Les mêmes essais pour les deux dialectes."""

    def test_sync_reads_every_submission_page_after_page(self):
        first = run_sync()
        second = run_sync()

        self.assertFalse(first.failed, first.errors)
        self.assertEqual((first.received, first.created), (VISITS, VISITS))
        self.assertEqual((second.received, second.unchanged), (VISITS, VISITS))
        self.assertEqual(first.mode, "live")

    def test_the_proof_photo_is_downloaded_over_http(self):
        run_sync()

        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)
        self.assertTrue(visit.photo.name.startswith(f"preuves/{PHOTO_VISIT}_bon_livraison"))
        with visit.photo.open("rb") as stored:
            self.assertEqual(stored.read(3), b"\xff\xd8\xff")  # copie réduite, en JPEG

    def test_a_validation_made_in_the_platform_is_written_in_kobo_and_kept_by_the_next_sync(self):
        run_sync()
        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)

        set_followup_validation(self.user, visit, APPROVED)
        kept_in_kobo = MockSubmission.objects.get(kobo_id=PHOTO_VISIT).payload["_validation_status"]
        after = run_sync()

        self.assertEqual(kept_in_kobo["uid"], "validation_status_approved")
        visit.refresh_from_db()
        self.assertEqual((visit.validation_status, visit.validated_by), (APPROVED, "suivi.essai"))
        self.assertEqual((after.updated, after.unchanged), (0, VISITS))  # rien n'a changé depuis la validation

    def test_a_validation_made_in_kobo_comes_back(self):
        run_sync()
        MockKobo().set_validation_status(get_form("suivi"), PHOTO_VISIT, REFUSED, "controle.kobo")

        run = run_sync()

        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)
        self.assertEqual(run.updated, 1)
        self.assertEqual((visit.validation_status, visit.validated_by), (REFUSED, self.kobo_reviewer))

    def test_a_correction_made_in_kobo_keeps_who_validated_the_visit_here(self):
        """Kobo ne connaît que le compte du jeton : la plateforme garde le nom de la personne qui a validé."""
        run_sync()
        set_followup_validation(self.user, FollowUp.objects.get(kobo_id=PHOTO_VISIT), APPROVED)
        row = MockSubmission.objects.get(kobo_id=PHOTO_VISIT)
        row.payload = {**row.payload, "commentaire": "Corrigé dans Kobo"}
        row.save()

        run = run_sync()

        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)
        self.assertEqual((run.updated, visit.comment), (1, "Corrigé dans Kobo"))
        self.assertEqual((visit.validation_status, visit.validated_by), (APPROVED, "suivi.essai"))

    def test_an_entry_made_in_the_platform_goes_to_kobo_then_comes_back_by_sync(self):
        StockItem.objects.create(code="riz_paddy", label="Riz paddy", unit="kg")
        fields = {"cooperative": "ESP", "article": "riz_paddy", "date_mouvement": "2027-04-12", "type_mouvement": IN,
                  "motif": next(iter(IN_REASONS)), "quantite": "1500", "piece": "BL-27"}

        result = record_entry("stock", self.user, fields)
        in_kobo = MockSubmission.objects.filter(asset_uid=get_form("stock").mock_uid)
        run = run_sync(form="stock")

        self.assertEqual(result, SENT)
        self.assertEqual(in_kobo.count(), 1)
        self.assertEqual((run.received, run.created, run.errors), (1, 1, []))
        movement = StockMovement.objects.get()
        self.assertEqual(movement.document, "BL-27")
        # Kobo note le compte du jeton ; la plateforme, elle, sait qui a fait la saisie.
        self.assertEqual((in_kobo.get().payload["_submitted_by"], movement.submitted_by), ("api", "suivi.essai"))
        self.assertEqual(run_sync(form="stock").unchanged, 1)

    def test_a_photo_sent_with_an_entry_is_kept_by_kobo_and_can_be_downloaded(self):
        spec, photo = get_form("suivi"), small_jpeg()
        fields = {"cooperative": "ESP", "engagement": "ESP-01", "date_visite": "2027-04-12", "etat": "en_cours",
                  "photo": "preuve.jpg"}
        payload = build_payload(spec, "suivi.essai", fields, kobo_id=0)

        get_kobo().submit(spec, payload, attachments=[("preuve.jpg", photo, "image/jpeg")])

        row = next(row for row in get_kobo().fetch_all(spec) if row["meta/instanceID"] == payload["meta/instanceID"])
        self.assertEqual([attachment["question_xpath"] for attachment in row["_attachments"]], ["photo"])
        self.assertEqual(get_kobo().attachment(row["_attachments"][0]), photo)

    def test_a_submission_deleted_through_the_api_is_gone(self):
        spec = get_form("suivi")

        get_kobo().delete_submission(spec, PHOTO_VISIT)

        self.assertEqual(MockSubmission.objects.filter(asset_uid=spec.mock_uid).count(), VISITS - 1)
        self.assertNotIn(PHOTO_VISIT, [row["_id"] for row in get_kobo().fetch_all(spec)])

    def test_a_refused_token_stops_the_sync_with_a_clear_reason(self):
        with self.settings(KOBO_TOKEN="jeton-faux"):
            run = run_sync()
            steps = run_check()

        self.assertTrue(run.failed)
        self.assertEqual(FollowUp.objects.count(), 0)
        self.assertFalse(any(step.ok for step in steps[:4]))  # les quatre formulaires
        self.assertIn("Jeton refusé", steps[0].detail)
        self.assertEqual(run.errors, [f"Formulaire «{NBSP}Suivi d'un engagement{NBSP}» non lu. "
                                      f"Jeton refusé (401){NBSP}: vérifiez KOBO_TOKEN."])

    def test_the_connection_test_names_each_form_with_its_submissions(self):
        steps = run_check(self.user)

        self.assertEqual([step.ok for step in steps], [True] * 5)
        self.assertEqual(steps[0].label, "Suivi d'un engagement")
        self.assertEqual(steps[4].label, "Envoi des saisies")
        self.assertIn("127.0.0.1", steps[4].detail)  # le serveur qui recevra les saisies faites dans la plateforme
        self.assertIn(f"{VISITS} soumissions", steps[0].detail)
        self.assertTrue(KoboExchange.objects.filter(operation__startswith="Test de connexion", ok=True).exists())

    def test_the_connection_test_explains_a_wrong_form_identifier(self):
        with self.settings(KOBO_ASSET_UID="424242"):
            steps = run_check()

        self.assertFalse(steps[0].ok)
        self.assertIn("introuvable", steps[0].detail)
        self.assertIn("KOBO_ASSET_UID", steps[0].detail)
        self.assertTrue(all(step.ok for step in steps[1:]))

    def test_the_connection_test_lists_the_questions_missing_in_the_form(self):
        with mock.patch("kobo.mock_api.form_questions", return_value=["cooperative", "engagement", "date_visite"]):
            steps = run_check()

        self.assertFalse(steps[0].ok)
        for name in ("etat", "photo"):
            self.assertIn(name, steps[0].detail)

    def test_without_a_published_message_the_sbcc_form_is_checked_without_its_messages_question(self):
        """Sans message publié, la plateforme dépose le formulaire des séances sans la question « messages » : Kobo
        refuse une liste sans réponse. Le test de connexion ne la réclame donc pas."""
        SbccMessage.objects.all().delete()
        with mock.patch("kobo.mock_api.form_questions", side_effect=without_messages):
            steps = run_check()

        self.assertEqual([step.detail for step in steps if not step.ok], [])

    def test_once_a_message_is_published_the_sbcc_form_must_ask_for_it(self):
        SbccMessage.objects.all().delete()
        SbccMessage.objects.create(code="M01", theme=next(iter(THEMES)), title="Message publié", text="Texte.",
                                   review_status=PUBLISHED)
        with mock.patch("kobo.mock_api.form_questions", side_effect=without_messages):
            steps = run_check()

        sbcc = next(step for step in steps if step.label == get_form("sbcc").title)
        self.assertFalse(sbcc.ok)
        self.assertIn("messages", sbcc.detail)

    def test_the_command_prints_the_result_and_fails_when_a_form_is_wrong(self):
        import io

        from django.core.management.base import CommandError

        output = io.StringIO()
        call_command("tester_kobo", stdout=output)
        self.assertIn("Suivi d'un engagement", output.getvalue())
        with self.settings(KOBO_ASSET_UID="424242"), self.assertRaises(CommandError):
            call_command("tester_kobo", stdout=io.StringIO())


@override_settings(**LIAISON)
class KoboToolboxLiaisonTests(KoboToolboxDialect, LiaisonCases, LiveServerTestCase):
    pass


@override_settings(**LIAISON)
class OnaLiaisonTests(OnaDialect, LiaisonCases, LiveServerTestCase):

    def test_ona_gives_the_review_as_a_code_and_the_photo_address_without_the_server(self):
        """Ce que le dialecte doit absorber : vérifié sur la réponse même du serveur simulé."""
        import requests

        url = f"{settings.KOBO_URL}/api/v1/data/{self.form_id('suivi')}"
        MockKobo().set_validation_status(get_form("suivi"), PHOTO_VISIT, APPROVED, "controle.kobo")

        rows = requests.get(url, params={"page": 1, "page_size": 100}, timeout=10,
                            headers={"Authorization": f"Token {settings.KOBO_MOCK_TOKEN}"}).json()

        row = next(item for item in rows if item["_id"] == PHOTO_VISIT)
        self.assertIsInstance(rows, list)
        self.assertEqual(row["_review_status"], "1")
        self.assertNotIn("_validation_status", row)
        self.assertTrue(row["_attachments"][0]["download_url"].startswith("/"))


# --- Le client seul, face à un petit serveur qui se comporte mal -----------------------------------------


@override_settings(KOBO_MODE="live", KOBO_RETRY_BACKOFF=0, KOBO_PAGE_SIZE=100, KOBO_ASSET_UID="aSuivi")
class ClientTests(SimpleTestCase):
    def setUp(self):
        self.addCleanup(close_kobo)

    def test_a_short_outage_is_retried(self):
        page = {"count": 1, "next": None, "previous": None, "results": [{"_id": 7}]}
        with ScriptedServer([(503, {}, b""), (502, {}, b""), json_answer(page)]) as server:
            rows = kobo_http.KoboToolboxClient(server.url, "jeton").fetch_all(get_form("suivi"))

        self.assertEqual(rows, [{"_id": 7}])
        self.assertEqual(len(server.seen), 3)

    def test_an_outage_that_lasts_ends_in_a_clear_error(self):
        import requests

        with ScriptedServer([(503, {}, b"")] * 8) as server:
            with self.assertRaises(requests.RequestException):
                kobo_http.KoboToolboxClient(server.url, "jeton").fetch_all(get_form("suivi"))

        self.assertLessEqual(len(server.seen), 4)  # un essai et trois reprises au plus

    def test_the_next_page_is_always_asked_to_the_configured_server(self):
        """Derrière un relais mal réglé, Kobo donne parfois l'adresse suivante en http ou avec un autre nom."""
        first = {"count": 2, "next": "http://autre-serveur.invalid/api/v2/assets/x/data/?start=1&limit=1",
                 "results": [{"_id": 1}]}
        last = {"count": 2, "next": None, "results": [{"_id": 2}]}
        with ScriptedServer([json_answer(first), json_answer(last)]) as server:
            rows = kobo_http.KoboToolboxClient(server.url, "jeton").fetch_all(get_form("suivi"))

        self.assertEqual([row["_id"] for row in rows], [1, 2])
        self.assertIn("start=1", server.seen[1])

    def test_ona_pages_stop_when_a_page_is_not_full_or_brings_nothing_new(self):
        full = [{"_id": number} for number in range(1, 101)]
        with ScriptedServer([json_answer(full), json_answer(full)]) as server:  # un serveur qui ignore la pagination
            rows = kobo_http.OnaClient(server.url, "jeton").fetch_all(get_form("suivi"))

        self.assertEqual(len(rows), 100)
        self.assertEqual(len(server.seen), 2)

    def test_a_photo_heavier_than_the_limit_is_not_kept(self):
        heavy = b"x" * 5000
        announced = (200, {"Content-Type": "image/jpeg"}, heavy)
        hidden = (200, {"Content-Type": "image/jpeg", "Transfer-Encoding": "chunked"},
                  b"1388\r\n" + heavy + b"\r\n0\r\n\r\n")  # 0x1388 = 5000 octets, taille non annoncée
        with mock.patch.object(kobo_http, "MAX_ATTACHMENT_BYTES", 1000):
            with ScriptedServer([announced, hidden, (200, {"Content-Type": "image/jpeg"}, b"petite")]) as server:
                client = kobo_http.KoboToolboxClient(server.url, "jeton")
                results = [client.attachment({"download_url": f"{server.url}/photo-{number}.jpg"}) for number in (1, 2, 3)]

        self.assertEqual(results, [None, None, b"petite"])

    def test_a_photo_address_without_the_server_is_asked_to_the_configured_server(self):
        """Ona donne l'adresse d'une photo sans le nom du serveur."""
        with ScriptedServer([(200, {"Content-Type": "image/jpeg"}, b"photo")]) as server:
            content = kobo_http.OnaClient(server.url, "jeton").attachment({"download_url": "/api/v1/files/9?filename=a/b.jpg"})

        self.assertEqual((content, server.seen), (b"photo", ["/api/v1/files/9?filename=a/b.jpg"]))

    def test_a_photo_is_only_fetched_from_the_configured_server(self):
        with ScriptedServer([]) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            elsewhere = client.attachment({"download_url": "http://127.0.0.1:9/photo.jpg"})
            other_scheme = client.attachment({"download_url": server.url.replace("http://", "https://") + "/p.jpg"})

        self.assertEqual((elsewhere, other_scheme, server.seen), (None, None, []))

    def test_a_photo_is_not_fetched_from_a_submission_address_of_another_server(self):
        """Une adresse d'envoi restée d'un ancien réglage ne devient pas un serveur de confiance pour les photos."""
        photo = (200, {"Content-Type": "image/jpeg"}, b"photo")
        with ScriptedServer([]) as server, ScriptedServer([photo]) as other:
            foreign = other.url.replace("127.0.0.1", "localhost")  # un autre nom : un autre serveur
            client = kobo_http.KoboToolboxClient(server.url, "jeton", f"{foreign}/submission")
            content = client.attachment({"download_url": f"{foreign}/photo.jpg"})

        self.assertEqual((content, other.seen), (None, []))

    def test_an_entry_sent_to_a_wrong_address_names_the_two_settings_to_check(self):
        asset = json_answer({"name": "Stock", "deployment__uuid": "f0rm-uu1d", "content": {"survey": []}})
        with ScriptedServer([asset, (404, {}, b"")]) as server, self.settings(KOBO_ASSET_UID_STOCK="aStock"):
            client = kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission")
            with self.assertRaises(KoboError) as refused:
                client.submit(get_form("stock"), {"cooperative": "ESP"})

        message = str(refused.exception)
        self.assertIn("Adresse d'envoi ou formulaire introuvable (404)", message)
        self.assertIn("KOBO_SUBMISSION_URL et KOBO_ASSET_UID_STOCK", message)

    def test_a_server_that_answers_with_a_web_page_is_explained(self):
        """Une adresse mal réglée mène souvent à une page d'accueil : ce n'est pas « serveur injoignable »."""
        page = (200, {"Content-Type": "text/html"}, b"<html><body>Connexion</body></html>")
        for client in (kobo_http.KoboToolboxClient, kobo_http.OnaClient):
            with self.subTest(client=client.api), ScriptedServer([page, page]) as server:
                with self.settings(KOBO_ASSET_UID="42"):
                    step = client(server.url, "jeton").check([get_form("suivi")])[0]

                self.assertFalse(step.ok)
                self.assertIn("Réponse inattendue du serveur", step.detail)

    def test_a_server_that_stays_down_is_explained_without_jargon(self):
        with ScriptedServer([(503, {}, b"")] * 8) as server, self.settings(KOBO_ASSET_UID="42"):
            step = kobo_http.KoboToolboxClient(server.url, "jeton").check([get_form("suivi")])[0]
        unreachable = kobo_http.KoboToolboxClient("http://127.0.0.1:9", "jeton")
        with self.settings(KOBO_ASSET_UID="42"):
            nobody = unreachable.check([get_form("suivi")])[0]

        self.assertEqual(step.detail, f"Le serveur a répondu 503{NBSP}: réessayez plus tard.")
        self.assertIn("Serveur injoignable", nobody.detail)
        self.assertNotIn("HTTPConnectionPool", nobody.detail)

    def test_an_entry_leaves_in_the_openrosa_format_with_the_identity_of_the_form(self):
        """Le format que KoboCollect utilise : un fichier XML, la racine au nom du formulaire, un numéro unique."""
        asset = json_answer({"name": "Stock", "deployment__uuid": "f0rm-uu1d", "content": {"survey": []}})
        created = (201, {"Content-Type": "text/xml"}, b"<OpenRosaResponse/>")
        payload = {"_id": 0, "cooperative": "ESP", "quantite": "1500", "motif": "Achat & don", "formhub/uuid": "autre",
                   "meta/instanceID": "uuid:1234", "_submitted_by": "suivi"}
        with ScriptedServer([asset, created]) as server, self.settings(KOBO_ASSET_UID_STOCK="aStock"):
            kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission").submit(get_form("stock"), payload)

        body = server.bodies[1].decode("utf-8")
        self.assertEqual(server.seen, ["/api/v2/assets/aStock/?format=json", "/submission"])
        self.assertEqual((server.headers[1]["Authorization"], server.headers[1]["X-OpenRosa-Version"]), ("Token jeton", "1.0"))
        self.assertIn('name="xml_submission_file"', body)
        self.assertIn('<aStock id="aStock">', body)
        self.assertIn("<formhub><uuid>f0rm-uu1d</uuid></formhub>", body)
        self.assertIn("<cooperative>ESP</cooperative><quantite>1500</quantite><motif>Achat &amp; don</motif>", body)
        self.assertIn("<meta><instanceID>uuid:1234</instanceID></meta>", body)
        self.assertNotIn("_submitted_by", body)

    def test_a_photo_travels_with_the_entry_under_its_file_name(self):
        asset = json_answer({"name": "Suivi", "deployment__uuid": "f0rm-uu1d", "content": {"survey": []}})
        created = (201, {"Content-Type": "text/xml"}, b"<OpenRosaResponse/>")
        payload = {"_id": 0, "cooperative": "ESP", "photo": "preuve.jpg", "meta/instanceID": "uuid:1234"}
        with ScriptedServer([asset, created]) as server, self.settings(KOBO_ASSET_UID="aSuivi"):
            kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission").submit(
                get_form("suivi"), payload, attachments=[("preuve.jpg", b"\xff\xd8contenu", "image/jpeg")])

        body = server.bodies[1]
        self.assertIn(b"<photo>preuve.jpg</photo>", body)
        self.assertIn(b'name="preuve.jpg"; filename="preuve.jpg"', body)
        self.assertIn(b"Content-Type: image/jpeg", body)
        self.assertIn(b"\xff\xd8contenu", body)

    def test_a_deletion_is_asked_once_at_the_address_of_the_submission(self):
        with ScriptedServer([(204, {}, b"")]) as server, self.settings(KOBO_ASSET_UID="aSuivi"):
            kobo_http.KoboToolboxClient(server.url, "jeton").delete_submission(get_form("suivi"), 77)
        with ScriptedServer([(204, {}, b"")]) as ona, self.settings(KOBO_ASSET_UID="4173"):
            kobo_http.OnaClient(ona.url, "jeton").delete_submission(get_form("suivi"), 77)

        self.assertEqual(server.seen, ["/api/v2/assets/aSuivi/data/77/"])
        self.assertEqual(ona.seen, ["/api/v1/data/4173/77"])

    def test_an_entry_still_leaves_when_the_server_does_not_give_the_unique_identifier(self):
        """Sans cet identifiant, Kobo retrouve le formulaire par son nom et par le compte du jeton."""
        asset = json_answer({"name": "Stock", "content": {"survey": []}})
        with ScriptedServer([asset, (202, {}, b"")]) as server, self.settings(KOBO_ASSET_UID_STOCK="aStock"):
            kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission").submit(
                get_form("stock"), {"cooperative": "ESP"})  # 202 : Kobo l'avait déjà, ce n'est pas une erreur

        self.assertIn('<aStock id="aStock"><cooperative>ESP</cooperative></aStock>', server.bodies[1].decode("utf-8"))

    def test_a_form_name_that_is_not_an_xml_name_is_sent_under_a_neutral_root(self):
        described = json_answer({"title": "Stock", "id_string": '2027 "stock"', "uuid": "u"})
        with ScriptedServer([described, (201, {}, b"")]) as server, self.settings(KOBO_ASSET_UID_STOCK="4273"):
            kobo_http.OnaClient(server.url, "jeton").submit(get_form("stock"), {"cooperative": "ESP"})

        self.assertIn("""<data id='2027 "stock"'><formhub>""", server.bodies[1].decode("utf-8"))

    def test_a_write_never_follows_a_redirection(self):
        """Suivie, une écriture arriverait changée en simple lecture, et passerait pour réussie."""
        moved = (302, {"Location": "/ailleurs"}, b"")
        asset = json_answer({"name": "Stock", "deployment__uuid": "u"})
        with ScriptedServer([moved, asset, moved]) as server, self.settings(KOBO_ASSET_UID="aUid", KOBO_ASSET_UID_STOCK="aStock"):
            client = kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission")
            with self.assertRaisesMessage(KoboError, "renvoie vers une autre adresse"):
                client.set_validation_status(get_form("suivi"), 5, APPROVED, "suivi.essai")
            with self.assertRaisesMessage(KoboError, "renvoie vers une autre adresse"):
                client.submit(get_form("stock"), {"cooperative": "ESP"})

        self.assertEqual(len(server.seen), 3)  # la validation, la description du formulaire, l'envoi : rien d'autre

    def test_an_answer_that_is_not_a_receipt_is_not_taken_for_one(self):
        asset = json_answer({"name": "Stock", "deployment__uuid": "u"})
        page = (200, {"Content-Type": "text/html"}, b"<html>Connexion</html>")
        with ScriptedServer([asset, page]) as server, self.settings(KOBO_ASSET_UID_STOCK="aStock"):
            with self.assertRaisesMessage(KoboError, "KOBO_SUBMISSION_URL"):
                kobo_http.KoboToolboxClient(server.url, "jeton", f"{server.url}/submission").submit(
                    get_form("stock"), {"cooperative": "ESP"})

    def test_ona_receives_the_entry_under_the_name_the_form_has_there(self):
        described = json_answer({"title": "Stock", "id_string": "stock_moda_2027", "uuid": "0na-uu1d", "num_of_submissions": 3})
        with ScriptedServer([described, (201, {}, b"")]) as server, self.settings(KOBO_ASSET_UID_STOCK="4273"):
            kobo_http.OnaClient(server.url, "jeton").submit(get_form("stock"), {"cooperative": "ESP"})

        self.assertEqual(server.seen, ["/api/v1/forms/4273", "/api/v1/submissions"])
        self.assertIn('<stock_moda_2027 id="stock_moda_2027">', server.bodies[1].decode("utf-8"))

    def test_entries_and_the_token_only_go_to_the_configured_server(self):
        """Une adresse d'envoi restée d'un ancien réglage n'envoie ni la saisie ni le jeton ailleurs."""
        for client, base, elsewhere in (
            (kobo_http.KoboToolboxClient, "https://kobo.exemple.org", "https://kc.kobotoolbox.org/submission"),
            (kobo_http.OnaClient, "https://moda.exemple.org", "https://kc.kobotoolbox.org/submission"),
            (kobo_http.KoboToolboxClient, "https://kf.exemple.org", "http://kc.exemple.org/submission"),  # en clair
        ):
            with self.subTest(base=base, elsewhere=elsewhere), self.settings(KOBO_ASSET_UID_STOCK="aStock"):
                with self.assertRaisesMessage(KoboError, "KOBO_SUBMISSION_URL"):
                    client(base, "jeton", elsewhere).submit(get_form("stock"), {"cooperative": "ESP"})

    def test_two_neighbour_names_of_one_domain_are_the_same_server(self):
        same = kobo_http.same_site
        self.assertTrue(same("https://kf.kobotoolbox.org", "https://kc.kobotoolbox.org/submission"))
        self.assertTrue(same("https://eu.kobotoolbox.org", "https://kc-eu.kobotoolbox.org/submission"))
        self.assertTrue(same("http://127.0.0.1:8000/kobo-mock", "http://127.0.0.1:8000/kobo-mock/submission"))
        self.assertFalse(same("https://moda.exemple.org", "https://kc.kobotoolbox.org/submission"))
        self.assertFalse(same("https://exemple.org", "https://autre.org/submission"))
        self.assertFalse(same("https://kf.exemple.org", "http://kc.exemple.org/submission"))
        self.assertFalse(same("http://10.0.0.1", "http://10.0.0.2/submission"))
        self.assertFalse(same("http://10.0.0.1", "http://11.0.0.1/submission"))  # deux adresses IP ne sont jamais voisines

    def test_the_photos_of_a_sync_travel_on_the_same_connection(self):
        """Une connexion par photo coûterait une négociation HTTPS à chaque fois : trop cher sur un réseau lent."""
        photo = (200, {"Content-Type": "image/jpeg"}, b"photo")
        with ScriptedServer([photo, photo, photo]) as server:
            with self.settings(KOBO_MODE="live", KOBO_API="kobotoolbox", KOBO_URL=server.url, KOBO_TOKEN="jeton"):
                for number in (1, 2, 3):
                    get_kobo().attachment({"download_url": f"{server.url}/photo-{number}.jpg"})

        self.assertEqual(len(server.seen), 3)
        self.assertEqual(len(set(server.connections)), 1)

    def test_new_settings_are_taken_at_once(self):
        with self.settings(KOBO_MODE="live", KOBO_API="kobotoolbox", KOBO_URL="http://127.0.0.1:9", KOBO_TOKEN="ancien"):
            before = get_kobo()
            with self.settings(KOBO_TOKEN="nouveau"):
                after = get_kobo()

        self.assertEqual(before.session.headers["Authorization"], "Token ancien")
        self.assertEqual(after.session.headers["Authorization"], "Token nouveau")

    def test_the_token_is_never_sent_to_another_server(self):
        with ScriptedServer([]) as server:
            client = kobo_http.OnaClient("http://127.0.0.1:9", "jeton")
            client.attachment({"download_url": f"{server.url}/photo.jpg"})

        self.assertEqual(server.seen, [])


class ReplacedPhotoTests(SimpleTestCase):
    def test_a_photo_deleted_in_kobo_is_skipped_for_the_one_that_replaced_it(self):
        old = {"download_url": "kobo-simule/ancienne.jpg", "question_xpath": "photo", "is_deleted": True}
        new = {"download_url": "kobo-simule/nouvelle.jpg", "question_xpath": "photo", "is_deleted": False}
        asked = []

        with mock.patch("kobo.sync.get_kobo") as kobo:
            kobo.return_value.attachment.side_effect = lambda attachment: asked.append(attachment["download_url"]) or b"x"
            content = kobo_sync._photo_content({"_id": 1, "_attachments": [old, new]}, "nouvelle.jpg")

        self.assertEqual((content, asked), (b"x", ["kobo-simule/nouvelle.jpg"]))


class SettingsTests(SimpleTestCase):
    def test_entries_only_go_to_the_public_server_when_it_is_the_one_configured(self):
        """Sans réglage, les saisies (et le jeton) ne partent pas vers kobotoolbox.org depuis un autre serveur."""
        from convergefood.settings import kobo_submission_default

        public = "https://kc.kobotoolbox.org/submission"
        self.assertEqual(kobo_submission_default("kobotoolbox", "https://kf.kobotoolbox.org"), public)
        self.assertEqual(kobo_submission_default("kobotoolbox", "https://kf.kobotoolbox.org/"), public)
        self.assertEqual(kobo_submission_default("kobotoolbox", "https://eu.kobotoolbox.org"), "https://kc-eu.kobotoolbox.org/submission")
        self.assertEqual(kobo_submission_default("kobotoolbox", "https://kobo.exemple.org"), "")
        self.assertEqual(kobo_submission_default("ona", "https://kf.kobotoolbox.org"), "")

    @override_settings(KOBO_MODE="live", KOBO_API="kobotoolbox", KOBO_URL="http://127.0.0.1:9", KOBO_TOKEN="jeton",
                       KOBO_SUBMISSION_URL="")
    def test_an_entry_without_a_destination_is_refused_with_the_setting_to_fill(self):
        self.addCleanup(close_kobo)

        with self.assertRaisesMessage(KoboError, "KOBO_SUBMISSION_URL"):
            get_kobo().submit(get_form("stock"), {"cooperative": "ESP"})


class WordingTests(SimpleTestCase):
    def test_the_number_of_submissions_is_written_the_french_way(self):
        self.assertEqual(submissions_label(0), "0 soumission")
        self.assertEqual(submissions_label(1), "1 soumission")
        self.assertEqual(submissions_label(12500), f"12{chr(160)}500 soumissions")
        self.assertEqual(submissions_label(None), "nombre de soumissions inconnu")


class NormalizeTests(SimpleTestCase):
    def test_an_ona_review_becomes_the_validation_status_of_the_platform(self):
        for code, expected in (("1", "validation_status_approved"), (2, "validation_status_not_approved"),
                               ("3", "validation_status_on_hold")):
            with self.subTest(code=code):
                row = kobo_http.normalize({"_id": 5, "_review_status": code})
                self.assertEqual(row["_validation_status"]["uid"], expected)

    def test_a_kobotoolbox_submission_is_left_as_it_is(self):
        row = {"_id": 5, "_validation_status": {"uid": "validation_status_on_hold"},
               "_attachments": [{"download_url": "https://kf.exemple.org/x.jpg"}]}

        self.assertEqual(kobo_http.normalize(row), row)


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True)
class PhotoRetryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_espoir_visits()

    def test_a_photo_that_could_not_be_downloaded_is_asked_again_at_the_next_sync(self):
        with mock.patch.object(MockKobo, "attachment", side_effect=KoboError("coupure")):
            run_sync()
        without_photo = FollowUp.objects.get(kobo_id=PHOTO_VISIT).photo.name

        second = run_sync()
        third = run_sync()

        self.assertEqual(without_photo, "")
        self.assertTrue(FollowUp.objects.get(kobo_id=PHOTO_VISIT).photo.name)
        self.assertEqual(second.updated, PHOTOS)
        self.assertEqual((third.updated, third.unchanged), (0, VISITS))

    def test_a_photo_that_stays_unreachable_does_not_count_as_a_change(self):
        with mock.patch.object(MockKobo, "attachment", return_value=None):
            run_sync()
            again = run_sync()

        self.assertEqual((again.updated, again.unchanged), (0, VISITS))


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True, KOBO_RETRY_BACKOFF=0)
class WriteFailureTests(TestCase):
    """Kobo en panne ou qui refuse : la personne lit pourquoi, rien ne change ici, et le journal garde la trace."""

    LIVE = {"KOBO_MODE": "live", "KOBO_TOKEN": "jeton", "KOBO_ASSET_UID": "aUid", "KOBO_ASSET_UID_STOCK": "4273",
            "KOBO_SUBMISSION_URL": ""}

    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_espoir_visits()
        run_sync()
        cls.user = make_user("suivi.essai", perms.SUIVI)

    def setUp(self):
        self.addCleanup(close_kobo)

    def test_an_entry_that_kobo_cannot_receive_is_refused_with_the_reason(self):
        described = json_answer({"title": "Stock", "id_string": "mouvement_stock", "uuid": "0na-uu1d"})
        script = [described, (503, {}, b""), (503, {}, b""), (503, {}, b"")]
        with ScriptedServer(script) as server, self.settings(KOBO_API="ona", KOBO_URL=server.url, **self.LIVE):
            with self.assertRaisesMessage(KoboError, "Kobo n'a pas reçu la saisie. Le serveur a répondu 503"):
                record_entry("stock", self.user, {"cooperative": "ESP"})

        # un envoi n'est jamais rejoué seul : il arriverait deux fois
        self.assertEqual(server.seen, ["/api/v1/forms/4273", "/api/v1/submissions"])
        failed = KoboExchange.objects.get(direction=KoboExchange.WRITE)
        self.assertEqual((failed.ok, failed.user), (False, self.user))
        self.assertIn("503", failed.detail)

    def test_a_validation_that_kobo_refuses_says_why_and_changes_nothing(self):
        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)
        with ScriptedServer([(403, {}, b"")]) as server, self.settings(KOBO_API="kobotoolbox", KOBO_URL=server.url, **self.LIVE):
            with self.assertRaisesMessage(KoboError, "Kobo n'a pas enregistré la validation. Accès refusé (403)"):
                set_followup_validation(self.user, visit, APPROVED)

        visit.refresh_from_db()
        self.assertEqual((visit.validation_status, visit.validated_by), ("", ""))
        detail = KoboExchange.objects.get(direction=KoboExchange.WRITE, ok=False).detail
        self.assertIn("Accès refusé (403)", detail)
        self.assertIn("n'a pas le droit d'écrire dans ce formulaire", detail)  # et non « de lire »

    def test_a_form_the_token_cannot_read_says_so(self):
        with ScriptedServer([(403, {}, b"")]) as server, self.settings(KOBO_API="kobotoolbox", KOBO_URL=server.url, **self.LIVE):
            run = run_sync()

        self.assertIn("n'a pas le droit de lire ce formulaire", " ".join(run.errors))

    def test_a_visit_deleted_in_kobo_cannot_be_validated_and_the_message_says_so(self):
        visit = FollowUp.objects.get(kobo_id=PHOTO_VISIT)
        with ScriptedServer([(404, {}, b"")]) as server, self.settings(KOBO_API="kobotoolbox", KOBO_URL=server.url, **self.LIVE):
            with self.assertRaisesMessage(KoboError, f"Soumission {PHOTO_VISIT} introuvable dans Kobo (404)"):
                set_followup_validation(self.user, visit, APPROVED)


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True)
class AuthorTests(TestCase):
    """Une saisie faite dans la plateforme revient de Kobo sous le compte du jeton : la plateforme rétablit la personne."""

    FIELDS = {"cooperative": "ESP", "article": "riz_paddy", "date_mouvement": "2027-04-12", "type_mouvement": IN,
              "motif": next(iter(IN_REASONS)), "quantite": "1500", "piece": "BL-27"}

    @classmethod
    def setUpTestData(cls):
        load_plans()
        StockItem.objects.create(code="riz_paddy", label="Riz paddy", unit="kg")

    def returned(self, uid: str) -> dict:
        return build_payload(get_form("stock"), "api", self.FIELDS, 42730001, uid=uid)

    def test_an_entry_received_live_keeps_the_person_who_made_it(self):
        SentEntry.objects.create(uuid="9d2c-essai", form="stock", author="coop.esp", sent_at=dates.now())

        apply_one(get_form("stock"), self.returned("9d2c-essai"))

        self.assertEqual(StockMovement.objects.get().submitted_by, "coop.esp")

    def test_a_sync_gives_the_person_back_only_to_the_entry_that_left_from_here(self):
        """Dans la même lecture : une saisie partie d'ici et une soumission faite sur un téléphone."""
        SentEntry.objects.create(uuid="9d2c-essai", form="stock", author="coop.esp", sent_at=dates.now())
        stock = get_form("stock")
        phone = {**build_payload(stock, "agent.b", {**self.FIELDS, "piece": "BL-28"}, 42730002, uid="autre-numero")}
        for payload in (self.returned("9d2c-essai"), phone):
            MockSubmission.objects.create(kobo_id=payload["_id"], asset_uid=stock.mock_uid, payload=payload)

        run_sync(form="stock")

        authors = dict(StockMovement.objects.values_list("document", "submitted_by"))
        self.assertEqual(authors, {"BL-27": "coop.esp", "BL-28": "agent.b"})

    def test_a_submission_made_on_a_phone_keeps_the_account_kobo_gives(self):
        SentEntry.objects.create(uuid="9d2c-essai", form="stock", author="coop.esp", sent_at=dates.now())

        apply_one(get_form("stock"), {**self.returned("autre-numero"), "_submitted_by": "agent.b"})

        self.assertEqual(StockMovement.objects.get().submitted_by, "agent.b")


@override_settings(MEDIA_ROOT=MEDIA, KOBO_MODE="mock", DEMO_MODE=True, KOBO_WEBHOOK_TOKEN="secret-essai")
class SimulatedApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_plans()
        load_espoir_visits()

    def get(self, path, token=None, **params):
        token = settings.KOBO_MOCK_TOKEN if token is None else token
        return self.client.get(path, params, headers={"Authorization": f"Token {token}"})

    def test_the_simulated_ona_asks_for_the_token(self):
        form_id = get_form("suivi").mock_form_id

        self.assertEqual(self.client.get(f"/kobo-mock/api/v1/data/{form_id}").status_code, 401)
        self.assertEqual(self.get(f"/kobo-mock/api/v1/data/{form_id}", token="faux").status_code, 401)
        self.assertEqual(self.get(f"/kobo-mock/api/v1/forms/{form_id}").json()["num_of_submissions"], VISITS)

    def test_the_form_description_lists_the_questions_in_both_dialects(self):
        form = get_form("suivi")

        asset = self.get(f"/kobo-mock/api/v2/assets/{form.mock_uid}/").json()
        described = self.get(f"/kobo-mock/api/v1/forms/{form.mock_form_id}").json()
        ona = self.get(f"/kobo-mock/api/v1/forms/{form.mock_form_id}/form.json").json()

        self.assertEqual(asset["deployment__submission_count"], VISITS)
        self.assertEqual(asset["deployment__uuid"], form.mock_uuid)  # ce qu'il faut pour envoyer une saisie
        self.assertEqual((described["id_string"], described["uuid"]), ("suivi_engagement", form.mock_uuid))
        self.assertIn("etat", [row["name"] for row in asset["content"]["survey"]])
        self.assertIn("etat", [row["name"] for row in ona["children"]])

    def send(self, path, xml, token=None):
        token = settings.KOBO_MOCK_TOKEN if token is None else token
        upload = SimpleUploadedFile("soumission.xml", xml.encode("utf-8"), content_type="text/xml")
        return self.client.post(path, {"xml_submission_file": upload}, headers={"Authorization": f"Token {token}"})

    def test_the_simulated_kobo_takes_an_entry_the_way_a_phone_sends_it(self):
        """Le format OpenRosa de KoboCollect : un fichier XML, le formulaire reconnu à son identifiant unique."""
        form = get_form("stock")
        xml = (f'<?xml version="1.0" encoding="utf-8"?><x id="x"><formhub><uuid>{form.mock_uuid}</uuid></formhub>'
               "<cooperative>ESP</cooperative><motif>Achat &amp; don</motif>"
               "<meta><instanceID>uuid:8c2f0d0e-essai</instanceID></meta></x>")

        refused = self.send("/kobo-mock/submission", xml, token="faux")
        created = self.send("/kobo-mock/submission", xml)
        again = self.send("/kobo-mock/submission", xml)  # le même envoi, rejoué : Kobo ne le garde qu'une fois

        row = MockSubmission.objects.get(asset_uid=form.mock_uid)
        self.assertEqual((refused.status_code, created.status_code, again.status_code), (401, 201, 202))
        self.assertEqual((row.payload["cooperative"], row.payload["motif"]), ("ESP", "Achat & don"))
        self.assertEqual((row.payload["meta/instanceID"], row.payload["_submitted_by"]), ("uuid:8c2f0d0e-essai", "api"))
        self.assertIn("OpenRosaResponse", created.content.decode("utf-8"))

    def test_the_simulated_ona_finds_the_form_by_its_name_too(self):
        xml = '<mouvement_stock id="mouvement_stock"><cooperative>ESP</cooperative></mouvement_stock>'

        by_name = self.send("/kobo-mock/api/v1/submissions", xml)
        strict = self.send("/kobo-mock/submission", xml)  # KoboToolbox, sans compte dans l'adresse : identifiant exigé

        self.assertEqual((by_name.status_code, strict.status_code), (201, 404))

    def test_the_simulated_kobo_refuses_an_entry_it_cannot_read_or_place(self):
        unknown = '<x id="x"><formhub><uuid>inconnu</uuid></formhub><cooperative>ESP</cooperative></x>'
        hostile = ('<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa">]><mouvement_stock id="mouvement_stock">'
                   "<cooperative>&a;</cooperative></mouvement_stock>")
        token = {"Authorization": f"Token {settings.KOBO_MOCK_TOKEN}"}

        self.assertEqual(self.send("/kobo-mock/submission", unknown).status_code, 404)
        self.assertEqual(self.send("/kobo-mock/api/v1/submissions", hostile).status_code, 400)
        self.assertEqual(self.send("/kobo-mock/api/v1/submissions", "pas du xml").status_code, 400)
        self.assertEqual(self.client.post("/kobo-mock/submission", {}, headers=token).status_code, 400)
        self.assertEqual(self.client.get("/kobo-mock/submission", headers=token).status_code, 405)
        self.assertEqual(MockSubmission.objects.filter(asset_uid=get_form("stock").mock_uid).count(), 0)

    def test_a_photo_is_served_only_with_the_token(self):
        listed = MockSubmission.objects.get(kobo_id=PHOTO_VISIT).payload["_attachments"][0]["download_url"]

        self.assertEqual(self.client.get(f"/kobo-mock/media/{listed}").status_code, 401)
        self.assertEqual(self.get(f"/kobo-mock/media/{listed}").status_code, 200)
        self.assertEqual(self.get("/kobo-mock/media/demo-media/..").status_code, 404)
        self.assertEqual(self.get("/kobo-mock/media/demo-media/..%5C..%5C.env").status_code, 404)
        self.assertEqual(self.get("/kobo-mock/media/ailleurs/bon_livraison.png").status_code, 404)

    def test_the_test_button_shows_each_form_and_changes_nothing(self):
        self.client.force_login(make_user("suivi.essai", perms.SUIVI))
        before = MockSubmission.objects.count()

        page = self.client.post("/synchronisation/tester/", follow=True)
        shown_again = self.client.get("/synchronisation/")

        self.assertContains(page, "Test de connexion")
        self.assertContains(page, f"{VISITS} soumissions dans le Kobo simulé.")
        self.assertEqual((MockSubmission.objects.count(), FollowUp.objects.count()), (before, 0))
        self.assertNotContains(shown_again, "Il ne modifie rien dans Kobo.")  # le résultat ne s'affiche qu'une fois
        self.assertTrue(KoboExchange.objects.filter(operation__startswith="Test de connexion", user__username="suivi.essai").exists())

    def test_the_connection_to_kobo_is_closed_when_the_page_is_served(self):
        """Une connexion laissée ouverte entre deux pages finit coupée par le serveur : l'écriture suivante échouerait."""
        self.client.force_login(make_user("suivi.essai", perms.SUIVI))
        live = {"KOBO_MODE": "live", "KOBO_API": "kobotoolbox", "KOBO_TOKEN": "jeton", "KOBO_ASSET_UID": "a",
                "KOBO_ASSET_UID_STOCK": "b", "KOBO_ASSET_UID_PRIX": "c", "KOBO_ASSET_UID_SBCC": "d"}
        with ScriptedServer([]) as server, self.settings(KOBO_URL=server.url, **live):  # le serveur répond 404 à tout
            self.client.post("/synchronisation/tester/")
            self.client.post("/synchronisation/tester/")

        self.assertEqual(len(server.seen), 8)  # quatre formulaires, deux fois
        self.assertEqual(len(set(server.connections)), 2)  # une connexion par page : ni une par requête, ni une pour tout

    def test_the_test_button_is_for_those_who_can_synchronise(self):
        self.client.force_login(make_user("lecteur.essai", perms.LECTEUR))

        self.assertEqual(self.client.post("/synchronisation/tester/").status_code, 403)
        self.assertFalse(KoboExchange.objects.exists())

    def test_the_test_runs_only_on_a_click(self):
        self.client.force_login(make_user("suivi.essai", perms.SUIVI))

        self.assertEqual(self.client.get("/synchronisation/tester/").status_code, 405)

    def test_a_submission_received_live_in_the_ona_form_keeps_its_review(self):
        payload = {**MockSubmission.objects.get(kobo_id=PHOTO_VISIT).payload, "_review_status": "2"}
        payload.pop("_validation_status", None)

        response = self.client.post("/api/kobo/suivi/", json.dumps(payload), content_type="application/json",
                                    headers={"Authorization": "Token secret-essai"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(FollowUp.objects.get(kobo_id=PHOTO_VISIT).validation_status, REFUSED)
