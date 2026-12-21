"""Recette avant la production : en mode production (DEMO_MODE=0), aucune page ne tombe en erreur serveur (500),
quel que soit le profil, même ouverte par une adresse tapée à la main.

Chaque adresse de l'application est ouverte (GET) par chaque profil et par un visiteur non connecté : la réponse
peut être une page, un renvoi, un refus (403), une page introuvable (404) ou « méthode non permise » (405), jamais 500.
Une adresse nouvelle qui prend des paramètres doit recevoir un exemple dans SAMPLES : le test le rappelle."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse

from core.demo import run_demo_setup
from core.testing import close_response

PROFILES = ("admin", "suivi.maroua", "lecteur", "agence.fao", "agent.a", "agent.b", "coop.esp", "membre.esp",
            "demande.esp", None)
SKIPPED_PREFIXES = ("admin", "kobo:mock_")  # administration de Django ; faux serveur Kobo (tests à part)
SKIPPED = {"core:media"}  # fichiers protégés : essayés par leurs propres tests (droits de chaque profil)


def samples() -> dict:
    """Un exemple de paramètres pour chaque adresse qui en prend (données de la démonstration)."""
    from kobo.models import MockSubmission
    from plans.models import ProgressDeclaration
    from registry.models import CooperativeDocument, MaturityAssessment, SheetUpdate
    from resources.models import Resource
    from sbcc.models import SbccMessage

    user_id = get_user_model().objects.get(username="demande.esp").pk
    declaration = ProgressDeclaration.objects.order_by("pk").first()
    update = SheetUpdate.objects.order_by("pk").first()
    document = CooperativeDocument.objects.order_by("pk").first()
    submission = MockSubmission.objects.order_by("pk").first()
    assessment = MaturityAssessment.objects.filter(cooperative__code="ESP").order_by("pk").first()
    resource = Resource.objects.order_by("pk").first()
    return {
        "plans:plan": {"code": "ESP"}, "plans:plan_visits": {"code": "ESP"},
        "plans:commitment": {"code": "ESP-07"}, "plans:declare": {"code": "ESP-07"},
        "plans:declaration_confirm": {"pk": declaration.pk}, "plans:declaration_send_back": {"pk": declaration.pk},
        "kobo:simulation_done": {"kobo_id": submission.kobo_id}, "kobo:validate": {"kobo_id": submission.kobo_id},
        "kobo:webhook": {"form_key": "plans"},
        "registry:cooperative": {"code": "ESP"}, "registry:cooperative_document_add": {"code": "ESP"},
        "registry:document_remove": {"pk": document.pk}, "registry:confirm": {"pk": update.pk},
        "registry:send_back": {"pk": update.pk},
        "registry:profile": {"code": "ESP"}, "registry:sheet_correct": {"code": "ESP"},
        "registry:maturity_add": {"code": "ESP"}, "registry:maturity_correct": {"code": "ESP", "pk": assessment.pk},
        "registry:diagnostic_correct": {"code": "ESP"},
        "resources:publish": {"pk": resource.pk}, "resources:send_back": {"pk": resource.pk},
        "resources:remove": {"pk": resource.pk},
        "stock:cooperative": {"code": "ESP"}, "stock:movement_add": {"code": "ESP", "kind": "entree"},
        "stock:card": {"code": "ESP", "article": "riz_paddy"},
        "prices:product": {"code": "riz_paddy"},
        "sbcc:message_image": {"code": SbccMessage.objects.order_by("pk").first().code},
        "sbcc:cooperative": {"code": "ESP"},
        "sbcc:message_edit": {"code": "NUT-01"}, "sbcc:advice_edit": {"code": "RIZ-01"},
        "sbcc:content_publish": {"kind": "conseil", "code": "RIZ-01"},
        "sbcc:content_send_back": {"kind": "conseil", "code": "RIZ-01"},
        "core:give_code": {"user_id": user_id}, "core:account_state": {"user_id": user_id, "state": "actif"},
        "core:access_action": {"user_id": user_id, "action": "accepter"},
        "core:quick_login": {"username": "coop.esp"},
    }


def named_routes(patterns=None, namespace=""):
    for pattern in get_resolver().url_patterns if patterns is None else patterns:
        if isinstance(pattern, URLResolver):
            inner = f"{namespace}:{pattern.namespace}" if namespace and pattern.namespace else (
                pattern.namespace or namespace)
            yield from named_routes(pattern.url_patterns, inner)
        elif isinstance(pattern, URLPattern) and pattern.name:
            yield (f"{namespace}:{pattern.name}" if namespace else pattern.name), pattern


def addresses() -> list[str]:
    examples = samples()
    urls, missing = [], []
    for name, pattern in named_routes():
        if name.startswith(SKIPPED_PREFIXES) or name in SKIPPED:
            continue
        if pattern.pattern.converters:
            if name not in examples:
                missing.append(name)
                continue
            urls.append(reverse(name, kwargs=examples[name]))
        else:
            urls.append(reverse(name))
    if missing:
        raise AssertionError(f"Adresses sans exemple dans SAMPLES : {', '.join(missing)}")
    return sorted(set(urls))


@override_settings(DEMO_MODE=False, DEMO_QUICK_LOGIN=False, PUBLIC_MODE=False)
class NoServerErrorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEMO_MODE=True):  # les données viennent de la démonstration, les pages non
            run_demo_setup(reset=True)

    def test_no_page_answers_with_a_server_error_in_production_mode(self):
        failures = []
        urls = addresses()
        self.client.raise_request_exception = False  # une page qui plante donne 500 : on les liste toutes
        self.assertGreater(len(urls), 60)
        for profile in PROFILES:
            self.client.logout()
            if profile:
                self.client.force_login(get_user_model().objects.get(username=profile))
            for url in urls:
                response = self.client.get(url)
                close_response(response)
                if response.status_code >= 500:
                    failures.append(f"{profile or 'visiteur'} {url} : {response.status_code}")
        self.assertEqual(failures, [])
