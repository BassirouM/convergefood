"""Kobo dans les deux sens pour chaque formulaire des modules (stocks, prix, séances SBCC).

Réception en direct : Kobo envoie la soumission à /api/kobo/<formulaire>/, la copie locale est mise à jour une
seule fois et l'échange est journalisé. Les saisies faites dans la plateforme partent d'abord dans Kobo
(tests de chaque module) ; la reconstruction depuis Kobo est testée dans core/tests/test_demo.py.
"""
import json

from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from kobo.models import KoboExchange, MockSubmission
from kobo.registry import get_form
from kobo.simulation import build_payload
from prices.models import PriceRecord
from sbcc.models import SbccSession
from stock.models import StockMovement

CASES = {
    "stock": ({"cooperative": "ESP", "article": "riz_paddy", "date_mouvement": "2027-04-19", "type_mouvement": "entree",
               "motif": "Apport des membres", "quantite": "200", "piece": "Bon 12"}, StockMovement),
    "prix": ({"semaine": "2027-01-25", "marche": "KAE", "prix_oignon": "310", "source": "Relevé de démonstration"},
             PriceRecord),
    "sbcc": ({"cooperative": "ESP", "date_seance": "2027-04-19", "theme": "hygiene", "type_seance": "causerie",
              "messages": "HYG-01 HYG-02", "animateur": "agent", "femmes": "12", "hommes": "6", "jeunes": "5",
              "lieu": "Yagoua"}, SbccSession),
}


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False, KOBO_MODE="mock", KOBO_WEBHOOK_TOKEN="secret-test")
class ModuleFormsLiveReceptionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def post(self, form: str, payload: dict):
        return self.client.post(f"/api/kobo/{form}/", data=json.dumps(payload), content_type="application/json",
                                headers={"Authorization": "Token secret-test"})

    def test_each_module_form_is_received_once_and_logged(self):
        for key, (fields, model) in CASES.items():
            with self.subTest(form=key):
                spec = get_form(key)
                kobo_id = spec.id_base + 900
                payload = build_payload(spec, "agent.b", fields, kobo_id)
                first = self.post(key, payload)
                self.assertEqual((first.status_code, first.json()["resultat"]), (201, "created"))
                self.assertTrue(model.objects.filter(kobo_id=kobo_id).exists())
                self.assertTrue(MockSubmission.objects.filter(kobo_id=kobo_id, asset_uid=spec.mock_uid).exists())
                again = self.post(key, payload)
                self.assertEqual((again.status_code, again.json()["resultat"]), (200, "unchanged"))
                self.assertTrue(KoboExchange.objects.filter(direction=KoboExchange.RECEIVE, form=key).exists())

    def test_wrong_submission_is_refused_with_its_reason(self):
        spec = get_form("sbcc")
        fields = {**CASES["sbcc"][0], "femmes": "3", "hommes": "2", "jeunes": "9"}
        response = self.post("sbcc", build_payload(spec, "agent.b", fields, spec.id_base + 901))
        self.assertEqual(response.status_code, 400)
        self.assertIn("le nombre de jeunes (9) ne peut pas dépasser le nombre de participants (5)",
                      response.json()["erreur"])
        self.assertFalse(SbccSession.objects.filter(kobo_id=spec.id_base + 901).exists())
