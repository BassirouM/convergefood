"""Contenus de conseil : les agences proposent des messages de sensibilisation et des conseils agricoles (texte, photo,
audio, vidéo) ; le PAM les valide avant leur publication ; les coopératives écoutent et regardent ce qui est publié."""
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils.html import escape
from PIL import Image

from core.demo import run_demo_setup
from core.testing import close_response
from sbcc.forms import message_choices
from sbcc.models import CropAdvice, SbccMessage

MP3 = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x64" + bytes(4000)
M4A = b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00M4A mp42isom" + bytes(3000)
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + bytes(6000)
AMR = b"#!AMR\n" + bytes(500)
MOV = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x00qt  " + bytes(500)


def user(username):
    return get_user_model().objects.get(username=username)


def upload(name, data, content_type="application/octet-stream"):
    return SimpleUploadedFile(name, data, content_type=content_type)


def png(name="affiche.png"):
    buffer = BytesIO()
    Image.new("RGB", (60, 40), "#007DBC").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def advice_post(**extra):
    data = {"sector": "riz", "months": ["6", "7"], "title": "Repiquer en lignes",
            "text": "Repiquez en lignes espacées de 20 cm : le désherbage est plus facile et le rendement monte.",
            "audio_language": "ff"}
    data.update(extra)
    return data


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class ContentReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def login(self, username):
        self.client.force_login(user(username))

    def media_status(self, url, username):
        self.login(username)
        response = self.client.get(url)
        close_response(response)
        return response.status_code

    def propose_advice(self, **extra):
        self.login("admin.fao")
        data = advice_post(audio=upload("conseil.m4a", M4A), video=upload("conseil.mp4", MP4), **extra)
        response = self.client.post("/sbcc/conseils/ajouter/", data)
        self.assertEqual(response.status_code, 302, getattr(response, "context", None) and response.context["form"].errors)
        return CropAdvice.objects.get(title="Repiquer en lignes")

    def test_the_pam_publishes_a_message_with_its_audio_at_once(self):
        self.login("suivi.maroua")
        response = self.client.post("/sbcc/messages/ajouter/", {
            "theme": "nutrition", "title": "Le haricot pour les enfants",
            "text": "Ajoutez du haricot à la bouillie des enfants deux fois par semaine.", "audience": "Parents",
            "audio": upload("haricot.mp3", MP3, "audio/mpeg"), "audio_language": "ff", "image": png(),
        })
        self.assertEqual(response.status_code, 302)
        message = SbccMessage.objects.get(title="Le haricot pour les enfants")
        self.assertEqual((message.review_status, message.organization), ("publie", ""))
        self.assertTrue(message.audio.name.startswith("sbcc/audio/") and message.audio.name.endswith(".mp3"))
        self.assertTrue(message.image.name.endswith(".webp"))
        self.login("coop.esp")
        page = self.client.get("/ma-cooperative/conseils/")
        self.assertContains(page, message.audio.url)
        self.assertContains(page, "Message audio en fulfulde")

    def test_an_agency_proposal_waits_for_the_pam_and_stays_hidden(self):
        advice = self.propose_advice()
        self.assertEqual((advice.review_status, advice.organization, advice.proposed_by.username),
                         ("attente", "FAO", "admin.fao"))
        self.assertTrue(advice.video.name.endswith(".mp4") and advice.audio.name.endswith(".m4a"))
        self.login("coop.esp")
        self.assertNotContains(self.client.get("/ma-cooperative/conseils/"), "Repiquer en lignes")
        self.login("suivi.maroua")
        self.assertNotContains(self.client.get("/sbcc/conseils/?filiere=riz"), "Repiquer en lignes")
        expected = {"coop.esp": 404, "agence.fao": 404, "agent.b": 404, "admin.fao": 200, "suivi.maroua": 200}
        for username, status in expected.items():
            with self.subTest(username=username):
                self.assertEqual(self.media_status(advice.video.url, username), status)

    def test_the_pam_validates_then_every_cooperative_of_the_chain_sees_it(self):
        advice = self.propose_advice()
        self.login("suivi.maroua")
        response = self.client.post(f"/sbcc/contenus/conseil/{advice.code}/valider/")
        self.assertRedirects(response, "/sbcc/contenus/", fetch_redirect_response=False)
        advice.refresh_from_db()
        self.assertEqual((advice.review_status, advice.reviewed_by.username), ("publie", "suivi.maroua"))
        self.login("coop.esp")
        page = self.client.get("/ma-cooperative/conseils/")
        self.assertContains(page, "Repiquer en lignes")
        self.assertContains(page, advice.video.url)
        self.assertContains(page, 'preload="none"')
        self.assertContains(page, "Conseil de la FAO")
        self.assertEqual(self.media_status(advice.audio.url, "coop.esp"), 200)

    def test_the_pam_sends_back_with_a_remark_and_the_agency_corrects(self):
        advice = self.propose_advice()
        self.login("suivi.maroua")
        self.client.post(f"/sbcc/contenus/conseil/{advice.code}/renvoyer/", {"remarque": ""})
        advice.refresh_from_db()
        self.assertEqual(advice.review_status, "attente")
        self.client.post(f"/sbcc/contenus/conseil/{advice.code}/renvoyer/",
                         {"remarque": "Précisez l'écartement entre les lignes."})
        advice.refresh_from_db()
        self.assertEqual(advice.review_status, "renvoye")
        self.login("admin.fao")
        self.assertContains(self.client.get("/sbcc/contenus/"), escape("Précisez l'écartement entre les lignes."))
        response = self.client.post(f"/sbcc/conseils/{advice.code}/modifier/",
                                    advice_post(text="Repiquez en lignes espacées de 20 cm sur 20 cm."))
        self.assertEqual(response.status_code, 302)
        advice.refresh_from_db()
        self.assertEqual((advice.review_status, advice.review_note), ("attente", ""))
        self.assertTrue(advice.video.name.endswith(".mp4"))  # les fichiers déjà envoyés restent

    def test_only_the_pam_validates(self):
        advice = self.propose_advice()
        for username in ("admin.fao", "agence.fao", "agent.b", "coop.esp", "membre.esp"):
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.post(f"/sbcc/contenus/conseil/{advice.code}/valider/").status_code, 403)
        advice.refresh_from_db()
        self.assertEqual(advice.review_status, "attente")

    def test_an_agency_changes_only_its_own_content_while_it_waits(self):
        self.login("admin.fao")
        self.assertEqual(self.client.get("/sbcc/messages/NUT-01/modifier/").status_code, 403)
        advice = self.propose_advice()
        self.login("suivi.maroua")
        self.client.post(f"/sbcc/contenus/conseil/{advice.code}/valider/")
        self.login("admin.fao")
        self.assertEqual(self.client.get(f"/sbcc/conseils/{advice.code}/modifier/").status_code, 403)
        self.login("suivi.maroua")
        self.assertEqual(self.client.get(f"/sbcc/conseils/{advice.code}/modifier/").status_code, 200)

    def test_files_that_phones_cannot_play_are_refused_with_the_reason(self):
        self.login("admin.fao")
        cases = {
            "audio": (upload("dictaphone.amr", AMR), "AMR"),
            "video": (upload("iphone.mov", MOV), "MP4"),
        }
        for field, (bad, words) in cases.items():
            with self.subTest(field=field):
                response = self.client.post("/sbcc/conseils/ajouter/", advice_post(**{field: bad}))
                self.assertEqual(response.status_code, 200)
                self.assertIn(words, " ".join(response.context["form"].errors[field]))
        response = self.client.post("/sbcc/conseils/ajouter/", advice_post(audio=upload("faux.mp3", b"pas du son")))
        self.assertIn("n'est pas un fichier audio", " ".join(response.context["form"].errors["audio"]))
        self.assertFalse(CropAdvice.objects.filter(title="Repiquer en lignes").exists())

    @override_settings(MAX_AUDIO_UPLOAD_BYTES=1000)
    def test_audio_size_is_limited(self):
        self.login("admin.fao")
        response = self.client.post("/sbcc/conseils/ajouter/", advice_post(audio=upload("long.mp3", MP3)))
        self.assertIn("au plus", " ".join(response.context["form"].errors["audio"]))

    def test_audio_and_video_are_sent_in_pieces_for_phones(self):
        advice = self.propose_advice()
        self.login("suivi.maroua")
        size = advice.audio.size
        response = self.client.get(advice.audio.url, HTTP_RANGE="bytes=0-99")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(response["Content-Range"], f"bytes 0-99/{size}")
        self.assertEqual(response["Content-Type"], "audio/mp4")
        self.assertEqual(len(b"".join(response.streaming_content)), 100)
        whole = self.client.get(advice.audio.url)
        self.assertEqual((whole.status_code, whole["Accept-Ranges"]), (200, "bytes"))
        close_response(whole)
        outside = self.client.get(advice.audio.url, HTTP_RANGE=f"bytes={size + 10}-")
        self.assertEqual((outside.status_code, outside["Content-Range"]), (416, f"bytes */{size}"))

    def test_pending_messages_stay_out_of_the_kobo_form(self):
        self.login("admin.fao")
        self.client.post("/sbcc/messages/ajouter/", {
            "theme": "hygiene", "title": "Couvrir l'eau de boisson", "text": "Couvrez toujours le canari d'eau.",
            "audience": "Familles"})
        message = SbccMessage.objects.get(title="Couvrir l'eau de boisson")
        self.assertEqual(message.review_status, "attente")
        self.assertNotIn(message.code, dict(message_choices()))
        self.assertEqual(SbccMessage.objects.filter(review_status="publie").count(), 12)

    def test_every_card_can_be_listened_to(self):
        self.login("coop.esp")
        page = self.client.get("/ma-cooperative/conseils/")
        self.assertContains(page, "data-listen")
        self.assertContains(page, "Écouter")


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class DemoContentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_demo_has_one_fao_advice_waiting_for_the_pam(self):
        waiting = CropAdvice.objects.filter(review_status="attente")
        self.assertEqual(list(waiting.values_list("organization", flat=True)), ["FAO"])
        self.client.force_login(user("suivi.maroua"))
        self.assertContains(self.client.get("/"), "1 contenu à valider")
        self.client.force_login(user("admin.fao"))
        self.assertContains(self.client.get("/"), "attend la validation de la coordination")
        self.assertContains(self.client.get("/sbcc/contenus/"), waiting.get().title)
