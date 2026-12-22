"""La coopérative déclare l'avancement d'un engagement, le PAM vérifie, la déclaration part dans Kobo.

Une déclaration ne compte pas tant que le PAM ne l'a pas confirmée. Confirmée, elle devient une soumission du formulaire
Kobo « Suivi d'un engagement » : Kobo reste la base de référence, la plateforme suit. Les agents consultent seulement.
"""
import shutil
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from core.demo import run_demo_setup
from core.tests.test_images import picture
from kobo.entries import send_entry
from kobo.formats import KoboError
from kobo.models import MockSubmission, SentEntry
from kobo.module import visits_to_validate
from kobo.sync import run_sync, validation_from
from kobo.validation import set_followup_validation
from plans import declarations
from plans.constants import APPROVED, REFUSED
from plans.models import Commitment, FollowUp, ProgressDeclaration
from plans.services import statuses_for

MEDIA = tempfile.mkdtemp(prefix="cf-declarations-media-")
NBSP = "\u00a0"
SACS = "ESP-06"  # « Utiliser des sacs hermétiques pour la moitié du stock », 30 % sur 50 %, partenaire B


def account(username):
    return get_user_model().objects.select_related("profile").get(username=username)


def commitment(code=SACS):
    return Commitment.objects.select_related("plan__cooperative").get(code=code)


def photo_upload(name="bon.jpg", size=(3000, 2000)):
    return SimpleUploadedFile(name, picture(size), content_type="image/jpeg")


class FakeLiveKobo:
    """Le vrai Kobo vu de la plateforme : reçoit la soumission (ou tombe en panne). Aucune sortie réseau."""

    mode = "live"

    def __init__(self, error=None):
        self.error = error
        self.sent = []

    def submit(self, form, payload, attachments=()):
        if self.error is not None:
            raise self.error
        self.sent.append((form.key, payload, list(attachments)))


@override_settings(MEDIA_ROOT=MEDIA, DEMO_MODE=True, PUBLIC_MODE=False, KOBO_MODE="mock")
class DeclarationTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        ProgressDeclaration.objects.all().delete()

    def login(self, username):
        self.client.force_login(account(username))

    def declare(self, **changes):
        data = {"state": "en_cours", "value": "40", "comment": "Sacs achetés pour 40 % du stock."}
        data.update(changes)
        return self.client.post(f"/engagements/{SACS}/declarer/", data)

    def waiting(self, value="40", photo=None):
        return declarations.declare(commitment(), by=account("coop.esp"), state="en_cours", value=Decimal(value),
                                    comment="Sacs achetés pour 40 % du stock.", photo=photo)


class DeclareTests(DeclarationTestCase):
    def test_the_cooperative_administrator_declares_progress(self):
        self.login("coop.esp")

        response = self.declare()

        self.assertRedirects(response, f"/engagements/{SACS}/", fetch_redirect_response=False)
        declaration = ProgressDeclaration.objects.get()
        self.assertEqual((declaration.status, declaration.declared_by, declaration.state, declaration.value),
                         (ProgressDeclaration.PENDING, account("coop.esp"), "en_cours", Decimal("40")))
        page = self.client.get(f"/engagements/{SACS}/")
        self.assertContains(page, f"Déclaration envoyée{NBSP}: la coordination la vérifie avant qu&#x27;elle parte dans Kobo.")

    def test_a_declaration_counts_only_once_verified(self):
        self.login("coop.esp")

        visits = FollowUp.objects.filter(commitment=commitment()).count()

        self.declare(value="45")

        self.assertEqual(statuses_for([commitment()])[commitment().pk].value, Decimal("30"))
        self.assertEqual(FollowUp.objects.filter(commitment=commitment()).count(), visits)

    def test_the_form_speaks_the_unit_and_the_last_checked_value(self):
        self.login("coop.esp")

        page = self.client.get(f"/engagements/{SACS}/declarer/")

        self.assertContains(page, "Déclarer l'avancement")
        self.assertContains(page, f"Cible{NBSP}: 50{NBSP}%")
        self.assertContains(page, f"dernière valeur vérifiée{NBSP}: 30{NBSP}%")
        self.assertContains(page, 'enctype="multipart/form-data"')

    def test_only_the_cooperative_administrator_declares(self):
        cases = (("membre.esp", 403), ("agent.b", 403), ("suivi.maroua", 403), ("admin", 403), ("coop.lum", 404))
        for username, status in cases:
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.get(f"/engagements/{SACS}/declarer/").status_code, status)
                self.assertEqual(self.declare().status_code, status)
        self.assertFalse(ProgressDeclaration.objects.exists())

    def test_one_declaration_waits_at_a_time(self):
        self.login("coop.esp")
        self.declare()

        response = self.client.post(f"/engagements/{SACS}/declarer/", {"state": "en_cours", "value": "45"},
                                    follow=True)

        self.assertContains(response, "Une déclaration attend déjà la vérification de la coordination.")
        self.assertEqual(ProgressDeclaration.objects.count(), 1)

    def test_a_finished_commitment_takes_no_declaration(self):
        self.login("coop.esp")

        response = self.client.post("/engagements/ESP-01/declarer/", {"state": "realise"}, follow=True)

        self.assertContains(response, f"Cet engagement est déjà réalisé{NBSP}: rien à déclarer.")
        self.assertFalse(ProgressDeclaration.objects.exists())

    def test_a_finished_commitment_page_offers_no_declaration(self):
        self.login("coop.esp")

        page = self.client.get("/engagements/ESP-01/")

        self.assertNotContains(page, 'href="/engagements/ESP-01/declarer/"')
        self.assertNotContains(page, "Déclarer l'avancement")

    def test_wrong_answers_are_explained(self):
        cases = {
            "Choisissez l&#x27;état de l&#x27;engagement.": {"state": ""},
            f"Choisissez «{NBSP}En cours{NBSP}» ou «{NBSP}Réalisé{NBSP}».": {"state": "abandonne"},
            "La valeur ne peut pas être négative.": {"value": "-3"},
            f"Valeur illisible{NBSP}: écrivez un nombre, par exemple 6,5.": {"value": "beaucoup"},
            "500 caractères au plus.": {"comment": "x" * 501},
        }
        self.login("coop.esp")
        for message, change in cases.items():
            with self.subTest(message=message):
                response = self.declare(**change)

                self.assertContains(response, message)
        self.assertFalse(ProgressDeclaration.objects.exists())

    def test_a_decimal_comma_is_understood(self):
        self.login("coop.esp")

        self.declare(value="42,5")

        self.assertEqual(ProgressDeclaration.objects.get().value, Decimal("42.5"))

    def test_the_photo_is_kept_small_upright_and_without_location(self):
        self.login("coop.esp")

        self.declare(photo=photo_upload())

        stored = ProgressDeclaration.objects.get().photo
        with Image.open(stored.open("rb")) as image:
            self.assertLessEqual(max(image.size), declarations.PHOTO_SIDE)
            self.assertEqual(dict(image.getexif()), {})
        self.assertTrue(stored.name.startswith("declarations/"))

    def test_a_file_that_is_not_a_photo_is_refused(self):
        self.login("coop.esp")

        response = self.declare(photo=SimpleUploadedFile("bon.jpg", b"pas une image", content_type="image/jpeg"))

        self.assertContains(response, "Ce fichier n&#x27;est pas une photo lisible (JPEG, PNG ou WEBP).")
        self.assertFalse(ProgressDeclaration.objects.exists())

    def test_the_photo_is_seen_only_by_who_sees_the_cooperative(self):
        declaration = self.waiting(photo=photo_upload())
        address = f"/media/{declaration.photo.name}"
        for username, status in (("coop.esp", 200), ("agent.b", 200), ("suivi.maroua", 200), ("coop.lum", 404)):
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.get(address).status_code, status)


class VerifyTests(DeclarationTestCase):
    def confirm(self, declaration, username="suivi.maroua"):
        self.login(username)
        return self.client.post(f"/declarations/{declaration.pk}/confirmer/", follow=True)

    def test_the_pam_confirms_and_kobo_receives_it(self):
        declaration = self.waiting()

        response = self.confirm(declaration)

        declaration.refresh_from_db()
        self.assertEqual((declaration.status, declaration.decided_by),
                         (ProgressDeclaration.CONFIRMED, account("suivi.maroua")))
        self.assertContains(response, f"Déclaration confirmée et envoyée dans Kobo{NBSP}: le plan de la coopérative "
                                      "Espoir est à jour.")
        sent = MockSubmission.objects.get(payload___uuid=declaration.submission_uuid).payload
        self.assertEqual((sent["engagement"], sent["etat"], sent["valeur_atteinte"], sent["_submitted_by"]),
                         ("ESP-06", "en_cours", "40", "suivi.maroua"))
        self.assertIn("Déclaration de la coopérative du 19 avril 2027, vérifiée par la coordination.", sent["commentaire"])
        self.assertIn("Sacs achetés pour 40 % du stock.", sent["commentaire"])
        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        self.assertEqual((followup.commitment, followup.value, followup.submitted_by),
                         (commitment(), Decimal("40"), "suivi.maroua"))
        self.assertEqual(statuses_for([commitment()])[commitment().pk].value, Decimal("40"))

    def test_the_photo_travels_to_kobo_with_the_declaration(self):
        declaration = self.waiting(photo=photo_upload())

        self.confirm(declaration)

        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        self.assertTrue(followup.photo)
        self.assertEqual(len(MockSubmission.objects.get(payload___uuid=declaration.submission_uuid).payload["_attachments"]), 1)

    def test_only_the_pam_verifies(self):
        declaration = self.waiting()
        for username in ("agent.a", "agent.b", "coop.esp", "membre.esp", "agence.fao", "admin.fao"):
            with self.subTest(username=username):
                self.login(username)

                for action in ("confirmer", "renvoyer"):
                    response = self.client.post(f"/declarations/{declaration.pk}/{action}/", {"remark": "Non."})

                    self.assertIn(response.status_code, (403, 404))
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.PENDING)
        self.assertFalse(FollowUp.objects.filter(kobo_uuid=declaration.submission_uuid).exists())

    def test_the_pam_sends_it_back_with_what_to_correct(self):
        declaration = self.waiting()
        self.login("suivi.maroua")

        self.client.post(f"/declarations/{declaration.pk}/renvoyer/", {"remark": "Joignez la photo du bon de livraison."})

        declaration.refresh_from_db()
        self.assertEqual((declaration.status, declaration.remark),
                         (ProgressDeclaration.RETURNED, "Joignez la photo du bon de livraison."))
        self.login("coop.esp")
        page = self.client.get(f"/engagements/{SACS}/")
        self.assertContains(page, "Joignez la photo du bon de livraison.")
        self.assertContains(page, f'href="/engagements/{SACS}/declarer/"')

    def test_sending_back_needs_a_remark(self):
        declaration = self.waiting()
        self.login("suivi.maroua")

        response = self.client.post(f"/declarations/{declaration.pk}/renvoyer/", {"remark": " "}, follow=True)

        self.assertContains(response, "Écrivez ce que la coopérative doit corriger.")
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.PENDING)

    def test_a_declaration_is_answered_once(self):
        declaration = self.waiting()
        self.confirm(declaration)

        response = self.confirm(declaration)

        self.assertContains(response, "Cette déclaration a déjà reçu une réponse.")
        self.assertEqual(FollowUp.objects.filter(kobo_uuid=declaration.submission_uuid).count(), 1)

    def test_actions_need_a_post(self):
        declaration = self.waiting()
        self.login("suivi.maroua")

        for action in ("confirmer", "renvoyer"):
            self.assertEqual(self.client.get(f"/declarations/{declaration.pk}/{action}/").status_code, 405)


@override_settings(KOBO_MODE="live")
class LiveKoboTests(DeclarationTestCase):
    def test_the_real_kobo_receives_the_declaration_and_its_photo(self):
        declaration = self.waiting(photo=photo_upload())
        kobo = FakeLiveKobo()
        self.login("suivi.maroua")

        with patch("kobo.entries.get_kobo", return_value=kobo):
            response = self.client.post(f"/declarations/{declaration.pk}/confirmer/", follow=True)

        form, payload, attachments = kobo.sent[0]
        self.assertEqual((form, payload["engagement"], payload["_uuid"]), ("suivi", "ESP-06", declaration.submission_uuid))
        self.assertEqual(attachments[0][0], payload["photo"])
        self.assertEqual(attachments[0][2], "image/jpeg")
        self.assertTrue(SentEntry.objects.filter(uuid=declaration.submission_uuid, author="suivi.maroua").exists())
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.CONFIRMED)
        self.assertContains(response, f"Déclaration confirmée et envoyée dans Kobo{NBSP}: elle comptera dans le plan à "
                                      "son retour de Kobo.")

    def test_when_kobo_does_not_answer_the_declaration_still_waits(self):
        declaration = self.waiting()
        self.login("suivi.maroua")

        with patch("kobo.entries.get_kobo", return_value=FakeLiveKobo(requests.ConnectionError("réseau coupé"))):
            response = self.client.post(f"/declarations/{declaration.pk}/confirmer/", follow=True)

        self.assertContains(response, "Kobo n&#x27;a pas reçu la déclaration.")
        self.assertContains(response, f"Elle reste à vérifier{NBSP}: réessayez plus tard.")
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.PENDING)
        self.assertFalse(FollowUp.objects.filter(kobo_uuid=declaration.submission_uuid).exists())

    def test_a_retry_after_a_failure_goes_through_under_the_same_number(self):
        declaration = self.waiting()
        self.login("suivi.maroua")
        with patch("kobo.entries.get_kobo", return_value=FakeLiveKobo(requests.ConnectionError("réseau coupé"))):
            self.client.post(f"/declarations/{declaration.pk}/confirmer/")
        kobo = FakeLiveKobo()

        with patch("kobo.entries.get_kobo", return_value=kobo):
            self.client.post(f"/declarations/{declaration.pk}/confirmer/")

        self.assertEqual(kobo.sent[0][1]["_uuid"], declaration.submission_uuid)
        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.CONFIRMED)


class NoDoubleInKoboTests(DeclarationTestCase):
    def test_the_same_entry_sent_twice_stays_one_copy(self):
        fields = {"cooperative": "ESP", "engagement": SACS, "date_visite": "2027-04-19", "etat": "en_cours",
                  "valeur_atteinte": "41"}

        first = send_entry("suivi", account("suivi.maroua"), fields, uid="3b1c7a52-0d3c-4a43-9a76-6f0c9d2e1f00")
        second = send_entry("suivi", account("suivi.maroua"), fields, uid="3b1c7a52-0d3c-4a43-9a76-6f0c9d2e1f00")

        self.assertEqual((first.result, second.result), ("created", "unchanged"))
        self.assertEqual(MockSubmission.objects.filter(payload___uuid=first.uuid).count(), 1)
        self.assertEqual(FollowUp.objects.filter(kobo_uuid=first.uuid).count(), 1)


class ListTests(DeclarationTestCase):
    def test_the_pam_sees_what_waits_for_it(self):
        self.waiting()
        self.login("suivi.maroua")

        page = self.client.get("/declarations/")

        self.assertContains(page, "Utiliser des sacs hermétiques pour la moitié du stock")
        self.assertContains(page, "Confirmer et envoyer dans Kobo")
        self.assertEqual(declarations.pending_count(account("suivi.maroua")), 1)

    def test_another_partner_sees_nothing_of_it(self):
        self.waiting()
        self.login("agent.a")

        page = self.client.get("/declarations/")

        self.assertNotContains(page, "Utiliser des sacs hermétiques")
        self.assertContains(page, "Aucune déclaration à vérifier.")
        self.assertEqual(declarations.pending_count(account("agent.a")), 0)

    def test_the_agent_of_the_partner_reads_without_verifying(self):
        self.waiting()
        self.login("agent.b")

        page = self.client.get("/declarations/")

        self.assertContains(page, "Utiliser des sacs hermétiques pour la moitié du stock")
        self.assertNotContains(page, "Confirmer et envoyer dans Kobo")
        self.assertContains(page, "À vérifier par la coordination.")

    def test_cooperatives_and_agencies_do_not_open_the_list(self):
        for username in ("coop.esp", "membre.esp", "agence.fao"):
            with self.subTest(username=username):
                self.login(username)

                self.assertEqual(self.client.get("/declarations/").status_code, 403)

    def test_the_commitment_page_says_who_verifies(self):
        self.waiting()
        for username in ("coop.esp", "membre.esp"):
            with self.subTest(username=username):
                self.login(username)

                page = self.client.get(f"/engagements/{SACS}/")

                self.assertContains(page, "En attente de la vérification de la coordination")
                self.assertNotContains(page, f'href="/engagements/{SACS}/declarer/"')

    def test_the_pam_verifies_from_the_commitment_page(self):
        self.waiting()
        self.login("suivi.maroua")

        page = self.client.get(f"/engagements/{SACS}/")

        self.assertContains(page, "Confirmer et envoyer dans Kobo")
        self.assertContains(page, "Renvoyer à la coopérative")

    def test_only_the_pam_sees_the_verification_buttons(self):
        self.waiting()
        for username in ("coop.esp", "membre.esp", "agent.b", "agence.fao"):
            with self.subTest(username=username):
                self.login(username)

                page = self.client.get(f"/engagements/{SACS}/")

                self.assertNotContains(page, "Confirmer et envoyer dans Kobo")
                self.assertNotContains(page, "Renvoyer à la coopérative")



class ServiceRuleTests(DeclarationTestCase):
    """Les règles tiennent aussi quand on appelle le service sans passer par les pages (commande, autre module)."""

    def test_only_the_cooperative_administrator_may_declare(self):
        with self.assertRaises(declarations.DeclarationError):
            declarations.declare(commitment(), by=account("membre.esp"), state="en_cours", value=Decimal("40"))

    def test_only_ongoing_or_done_may_be_declared(self):
        with self.assertRaises(declarations.DeclarationError):
            declarations.declare(commitment(), by=account("coop.esp"), state="abandonne")

    def test_a_negative_value_is_refused(self):
        with self.assertRaises(declarations.DeclarationError):
            declarations.declare(commitment(), by=account("coop.esp"), state="en_cours", value=Decimal("-1"))
        self.assertFalse(ProgressDeclaration.objects.exists())

    def test_only_the_pam_may_answer(self):
        pending = self.waiting()
        for username in ("coop.esp", "agent.b", "agent.a", "agence.fao", "admin.fao"):
            with self.subTest(username=username):
                with self.assertRaises(declarations.DeclarationError):
                    declarations.confirm(pending, account(username))
                with self.assertRaises(declarations.DeclarationError):
                    declarations.send_back(pending, account(username), "Photo floue.")
        pending.refresh_from_db()
        self.assertEqual(pending.status, ProgressDeclaration.PENDING)

    def test_an_answered_declaration_is_not_confirmed_afterwards(self):
        pending = self.waiting()
        declarations.send_back(pending, account("suivi.maroua"), "Photo floue.")
        visits = FollowUp.objects.count()

        with self.assertRaises(declarations.DeclarationError):
            declarations.confirm(pending, account("suivi.maroua"))
        self.assertEqual(FollowUp.objects.count(), visits)

    def test_the_visit_sent_to_kobo_is_dated_the_day_of_the_declaration_in_douala(self):
        pending = self.waiting()
        ProgressDeclaration.objects.filter(pk=pending.pk).update(
            declared_at=datetime(2027, 4, 17, 23, 30, tzinfo=timezone.utc))  # 0 h 30 le 18 avril à Douala
        pending.refresh_from_db()

        self.assertEqual(declarations.kobo_fields(pending)["date_visite"], "2027-04-18")

    def test_a_cooperative_account_sees_only_its_own_declarations(self):
        own = self.waiting()
        other = Commitment.objects.exclude(plan__cooperative__code="ESP").first()
        ProgressDeclaration.objects.create(commitment=other, state="en_cours", declared_by=account("admin"),
                                           declared_at=own.declared_at)

        self.assertEqual(list(declarations.scoped(account("coop.esp"))), [own])
        self.assertEqual(declarations.scoped(account("admin")).count(), 2)

    def test_only_the_pam_gets_a_number_on_the_menu(self):
        self.waiting()

        self.assertEqual(declarations.pending_count(account("suivi.maroua")), 1)
        self.assertEqual(declarations.pending_count(account("admin")), 1)
        self.assertEqual(declarations.pending_count(account("agent.b")), 0)
        self.assertEqual(declarations.pending_count(account("coop.esp")), 0)


class DemoTests(DeclarationTestCase):
    def setUp(self):
        """Pas d'effacement : la démonstration prépare sa déclaration en attente."""

    def test_the_demo_has_one_declaration_waiting_for_the_pam(self):
        waiting = ProgressDeclaration.objects.get(status=ProgressDeclaration.PENDING)

        self.assertEqual((waiting.commitment.code, waiting.declared_by.username), ("ESP-07", "coop.esp"))
        self.assertEqual(declarations.pending_count(account("suivi.maroua")), 1)


class ConfirmedCopyTests(DeclarationTestCase):
    """Une déclaration confirmée par la coordination ne revient pas dans « Visites à valider » : sa copie Kobo est
    validée au nom de qui l'a confirmée, dans Kobo comme ici. Une visite d'agent attend toujours le PAM."""

    def confirm(self, declaration, username="admin"):
        self.login(username)
        return self.client.post(f"/declarations/{declaration.pk}/confirmer/", follow=True)

    def mark_confirmed(self, declaration, username="suivi.maroua"):
        ProgressDeclaration.objects.filter(pk=declaration.pk).update(
            status=ProgressDeclaration.CONFIRMED, decided_by=account(username))

    def test_a_confirmed_declaration_does_not_come_back_as_a_visit_to_validate(self):
        before = visits_to_validate(account("admin"))
        declaration = self.waiting()

        self.confirm(declaration)

        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        self.assertEqual((followup.validation_status, followup.validated_by), (APPROVED, "admin"))
        self.assertEqual(visits_to_validate(account("admin")), before)
        kobo_copy = MockSubmission.objects.get(payload___uuid=declaration.submission_uuid).payload
        self.assertEqual(validation_from(kobo_copy)[:2], (APPROVED, "admin"))

    def test_a_copy_arriving_after_the_confirmation_is_validated_in_the_name_of_who_confirmed(self):
        declaration = self.waiting()
        self.mark_confirmed(declaration)

        send_entry("suivi", account("suivi.maroua"), declarations.kobo_fields(declaration),
                   uid=declaration.submission_uuid)

        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        self.assertEqual((followup.validation_status, followup.validated_by), (APPROVED, "suivi.maroua"))

    def test_the_next_synchronisation_validates_a_copy_left_waiting(self):
        declaration = self.waiting()
        send_entry("suivi", account("suivi.maroua"), declarations.kobo_fields(declaration),
                   uid=declaration.submission_uuid)
        self.mark_confirmed(declaration)

        run_sync(form="suivi")

        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        self.assertEqual((followup.validation_status, followup.validated_by), (APPROVED, "suivi.maroua"))

    def test_a_copy_the_pam_has_since_refused_stays_refused(self):
        declaration = self.waiting()
        self.confirm(declaration)
        followup = FollowUp.objects.get(kobo_uuid=declaration.submission_uuid)
        set_followup_validation(account("admin"), followup, REFUSED)

        run_sync(form="suivi")

        followup.refresh_from_db()
        self.assertEqual(followup.validation_status, REFUSED)

    def test_a_visit_from_an_agent_still_waits_for_the_pam(self):
        fields = {"engagement": SACS, "date_visite": "2027-04-19", "etat": "en_cours", "valeur_atteinte": "35",
                  "commentaire": "Visite du magasin de la coopérative."}

        sent = send_entry("suivi", account("agent.b"), fields)

        self.assertEqual(FollowUp.objects.get(kobo_uuid=sent.uuid).validation_status, "")

    def test_when_kobo_refuses_the_validation_the_copy_waits_for_the_pam(self):
        declaration = self.waiting()
        refusing = MagicMock()
        refusing.set_validation_status.side_effect = KoboError("Kobo ne répond pas.")

        with patch("kobo.validation.get_kobo", return_value=refusing):
            response = self.confirm(declaration)

        declaration.refresh_from_db()
        self.assertEqual(declaration.status, ProgressDeclaration.CONFIRMED)
        self.assertContains(response, "Déclaration confirmée et envoyée dans Kobo")
        self.assertEqual(FollowUp.objects.get(kobo_uuid=declaration.submission_uuid).validation_status, "")
