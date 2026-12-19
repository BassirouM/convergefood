"""SBCC et conseils par filière dans l'espace coopérative."""
from io import BytesIO

import openpyxl
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from kobo.models import MockSubmission
from kobo.registry import get_form
from kobo.sync import run_sync
from plans.models import Cooperative
from sbcc import services
from sbcc.models import CropAdvice, SbccMessage, SbccSession


def user(username):
    return get_user_model().objects.get(username=username)


def plain(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\u202f", " ")


def session_data(**changes) -> dict:
    data = {"cooperative": "ESP", "day": "2027-04-19", "theme": "nutrition", "kind": "causerie",
            "messages": ["NUT-01", "NUT-04"], "facilitator": "agent", "women": "18", "men": "9",
            "youth": "11", "place": "Siège de la coopérative, Yagoua", "notes": ""}
    data.update(changes)
    return data


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class SbccTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_page_figures_say_women_and_men(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/sbcc/")
        self.assertContains(response, '<div class="kl">femmes</div>')
        self.assertContains(response, '<div class="kl">hommes</div>')

    def test_home_figures_say_women_and_men(self):
        labels = [figure.label for figure in services.home_summary(user("suivi.maroua")).figures]
        self.assertEqual(labels, ["séances de sensibilisation", "femmes", "hommes"])

    def kobo_count(self) -> int:
        return MockSubmission.objects.filter(asset_uid=get_form("sbcc").mock_uid).count()

    def test_sessions_come_from_the_kobo_form(self):
        self.assertEqual((SbccMessage.objects.count(), SbccSession.objects.count(), self.kobo_count()), (12, 22, 22))
        run = run_sync(form="sbcc")
        self.assertEqual((run.received, run.created, run.unchanged, run.error_count), (22, 0, 22, 0))

    def test_participants_and_themes(self):
        stats = services.session_stats(SbccSession.objects.all())
        self.assertEqual((stats.sessions, stats.women, stats.men, stats.youth), (22, 400, 198, 141))
        self.assertEqual({row.code: row.count for row in stats.by_theme},
                         {"nutrition": 10, "hygiene": 5, "post_recolte": 4, "genre": 3})

    def test_youth_cannot_outnumber_the_participants(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/sbcc/ajouter/", session_data(women="10", men="5", youth="16"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Le nombre de jeunes (16) ne peut pas dépasser le nombre de participants (15).",
                      plain(response.content.decode()))
        self.assertEqual(self.kobo_count(), 22)

    def test_session_date_cannot_be_after_today(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/sbcc/ajouter/", session_data(day="2027-04-20"))
        self.assertIn("La date ne peut pas être après le 19 avril 2027.", plain(response.content.decode()))

    def test_the_pam_records_a_session_through_kobo(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.post("/sbcc/ajouter/", session_data())
        self.assertRedirects(response, "/sbcc/", fetch_redirect_response=False)
        self.assertEqual(self.kobo_count(), 23)
        session = SbccSession.objects.get(cooperative__code="ESP", day="2027-04-19")
        self.assertEqual((session.women, session.men, session.youth), (18, 9, 11))
        self.assertEqual(sorted(session.messages.values_list("code", flat=True)), ["NUT-01", "NUT-04"])
        page = self.client.get("/sbcc/")
        self.assertIn("Séance enregistrée dans Kobo : causerie à Espoir, 19 avril 2027 (27 participants).",
                      plain(page.content.decode()))

    def test_an_agent_records_nothing(self):
        self.client.force_login(user("agent.b"))
        response = self.client.post("/sbcc/ajouter/", session_data())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.kobo_count(), 22)

    def test_who_may_add_a_session(self):
        for username, code in (("admin", 200), ("suivi.maroua", 200), ("agent.a", 403), ("lecteur", 403),
                               ("agence.fao", 403), ("admin.fao", 403), ("coop.esp", 403), ("membre.esp", 403)):
            self.client.force_login(user(username))
            with self.subTest(username=username):
                self.assertEqual(self.client.get("/sbcc/ajouter/").status_code, code)

    def test_filters_and_excel_export(self):
        self.client.force_login(user("lecteur"))
        self.assertEqual(self.client.get("/sbcc/?theme=nutrition").context["stats"].sessions, 10)
        self.assertEqual(self.client.get("/sbcc/?periode=2027-04").context["stats"].sessions, 10)
        self.assertEqual(self.client.get("/sbcc/?cooperative=UNT").context["stats"].sessions, 2)
        sheet = openpyxl.load_workbook(BytesIO(self.client.get("/sbcc/?format=xlsx").content)).active
        self.assertEqual(sheet.max_row, 23)
        sheet = openpyxl.load_workbook(BytesIO(self.client.get("/sbcc/?theme=genre&format=xlsx").content)).active
        self.assertEqual(sheet.max_row, 4)

    def test_messages_page(self):
        self.client.force_login(user("coop.esp"))
        response = self.client.get("/sbcc/messages/")
        self.assertContains(response, "Messages de démonstration, à valider par l'équipe nutrition")
        self.assertEqual(sum(len(group["messages"]) for group in response.context["groups"]), 12)

    def test_cooperative_advice_tab(self):
        self.client.force_login(user("coop.unt"))
        self.assertRedirects(self.client.get("/sbcc/"), "/ma-cooperative/conseils/", fetch_redirect_response=False)
        response = self.client.get("/ma-cooperative/conseils/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({advice.sector for advice in response.context["advice"].now + response.context["advice"].later},
                         {"riz"})
        self.assertEqual(len(response.context["sessions"]), 2)
        self.assertContains(response, "à valider par les services techniques")

    def test_advice_follows_the_sector_and_the_month(self):
        espoir = Cooperative.objects.get(code="ESP")
        advice = services.advice_for(espoir, month=4)
        self.assertTrue(advice.now)
        self.assertTrue(all(4 in item.month_list or not item.month_list for item in advice.now))
        self.assertTrue(all(item.sector == "riz" for item in advice.now + advice.later))
        sectors = set(Cooperative.objects.values_list("sector", flat=True))
        self.assertEqual(set(CropAdvice.objects.values_list("sector", flat=True)) & sectors, sectors)

    def test_season_wording(self):
        self.assertEqual(services.months_text([3, 4, 5]), "de mars à mai")
        self.assertEqual(services.months_text([10, 11, 12]), "d'octobre à décembre")
        self.assertEqual(services.months_text([11, 12, 1]), "de novembre à janvier")
        self.assertEqual(services.months_text([9, 10]), "septembre et octobre")
        self.assertEqual(services.months_text([4, 5, 10, 11, 12]), "avril et mai, d'octobre à décembre")
        self.assertEqual(services.months_text([]), "toute l'année")

    def test_advice_points_to_a_low_stock(self):
        solidarite = Cooperative.objects.get(code="SOL")  # aliment volaille sous le seuil
        advice = services.advice_for(solidarite, month=4)
        self.assertTrue(any(item.low_stock for item in advice.now + advice.later))
