"""Alertes, calculées à la volée par chaque module actif."""
from collections import Counter

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from alerts.services import alert_count, compute_alerts
from core.demo import run_demo_setup
from plans.models import Cooperative


def user(username):
    return get_user_model().objects.get(username=username)


def plain(text: str) -> str:
    return text.replace(" ", " ").replace(" ", " ")


def by_type(alerts) -> dict:
    return dict(Counter(alert.type for alert in alerts))


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class AlertTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_follow_up_office_gets_17_alerts(self):
        alerts = compute_alerts(user("suivi.maroua"))
        self.assertEqual(len(alerts), 17)
        self.assertEqual(by_type(alerts), {"engagement_en_retard": 6, "echeance_proche": 4, "sans_visite": 2,
                                           "stock_bas": 3, "variation_prix": 2})
        self.assertEqual([alert.level for alert in alerts[:8]], ["haute"] * 8)
        self.assertEqual(alerts[-1].level, "information")

    def test_spec_texts(self):
        titles = {plain(alert.title) for alert in compute_alerts(user("suivi.maroua"))}
        for text in (
            "Espoir : « Tenir l'assemblée générale et afficher le compte rendu » est en retard de 19 jours.",
            "Espoir : « Élire au moins 2 femmes au bureau » arrive à échéance le 30 avril (dans 11 jours).",
            "Avenir n'a pas reçu de visite depuis 48 jours (dernière visite le 2 mars).",
            "Avenir : stock de riz paddy bas (350 kg, seuil 1 000 kg).",
            "Oignon à Maroua : hausse de 18 % en une semaine (250 → 295 FCFA/kg).",
        ):
            self.assertIn(text, titles)

    def test_cooperative_account_gets_its_own_two_alerts(self):
        for username in ("coop.esp", "membre.esp"):
            alerts = compute_alerts(user(username))
            self.assertEqual(by_type(alerts), {"engagement_en_retard": 1, "echeance_proche": 1}, username)
            self.assertEqual({alert.cooperative.code for alert in alerts}, {"ESP"})

    def test_partner_agent_gets_its_cooperatives_and_prices(self):
        alerts = compute_alerts(user("agent.b"))
        partner_b = set(Cooperative.objects.filter(partner__code="B").values_list("code", flat=True))
        coop_alerts = [alert for alert in alerts if alert.cooperative is not None]
        self.assertTrue(coop_alerts)
        self.assertTrue({alert.cooperative.code for alert in coop_alerts} <= partner_b)
        self.assertEqual(by_type(alerts).get("variation_prix"), 2)
        self.assertLess(len(alerts), 17)

    def test_alert_count_matches(self):
        self.assertEqual(alert_count(user("suivi.maroua")), 17)
        self.assertEqual(alert_count(user("coop.esp")), 2)

    def test_page_groups_by_level_and_filters(self):
        self.client.force_login(user("suivi.maroua"))
        response = self.client.get("/alertes/")
        self.assertEqual([(group["level"], len(group["alerts"])) for group in response.context["groups"]],
                         [("haute", 8), ("moyenne", 7), ("information", 2)])
        self.assertContains(response, "Haute")
        self.assertEqual(len(self.client.get("/alertes/?niveau=moyenne").context["alerts"]), 7)
        self.assertEqual(len(self.client.get("/alertes/?type=stock_bas").context["alerts"]), 3)
        avenir = self.client.get("/alertes/?cooperative=AVE").context["alerts"]
        self.assertTrue(avenir)
        self.assertEqual({alert.cooperative.code for alert in avenir}, {"AVE"})

    def test_each_alert_leads_to_its_object(self):
        self.client.force_login(user("suivi.maroua"))
        for alert in compute_alerts(user("suivi.maroua")):
            with self.subTest(alert=alert.title):
                self.assertEqual(self.client.get(alert.url).status_code, 200)

    def test_bell_and_cooperative_tab(self):
        self.client.force_login(user("suivi.maroua"))
        self.assertContains(self.client.get("/"), 'aria-label="17 alertes"')
        self.client.force_login(user("coop.esp"))
        self.assertRedirects(self.client.get("/alertes/"), "/ma-cooperative/alertes/", fetch_redirect_response=False)
        response = self.client.get("/ma-cooperative/alertes/")
        self.assertEqual(len(response.context["alerts"]), 2)
        for alert in response.context["alerts"]:
            self.assertEqual(self.client.get(alert.url).status_code, 200)
