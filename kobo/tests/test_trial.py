"""Créer les formulaires dans un compte Kobo, puis essayer la liaison de bout en bout."""
import io
import json
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import LiveServerTestCase, TestCase, override_settings

from kobo import http as kobo_http
from kobo import provisioning
from kobo.formats import KoboError
from kobo.models import KoboExchange, MockSubmission
from kobo.registry import get_form
from kobo.tests.scripted import ScriptedServer, json_answer
from kobo.tests.test_liaison import LIAISON, KoboToolboxDialect, LiveKobo, OnaDialect
from kobo.tests.test_xlsform import load_catalogue, load_references
from kobo.trial import run_trial
from plans.models import FollowUp
from stock.models import StockMovement

STOCK_TITLE = "Mouvement de stock (site de test)"  # le titre que ce site de test donne au formulaire dans Kobo
ASSETS = "/api/v2/assets/?format=json&limit=100"
POLL = "/api/v2/imports/iImport/?format=json"


def no_wait(seconds):
    """Les essais n'attendent pas : le serveur d'essai répond tout de suite."""


def assets(*rows, following=None):
    """Une page de la liste des formulaires d'un compte."""
    return json_answer({"count": len(rows), "next": following, "results": list(rows)})


def importing(status="processing", **more):
    return json_answer({"uid": "iImport", "status": status, **more})


@override_settings(KOBO_MODE="live", KOBO_API="kobotoolbox", KOBO_RETRY_BACKOFF=0, DEMO_MODE=True, KOBO_ASSET_UID_STOCK="")
class ProvisioningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_references()

    def install(self, script):
        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                return provisioning.Account(client).install(get_form("stock"), sleep=no_wait), server
            finally:
                client.session.close()

    def test_a_form_missing_in_the_account_is_created_named_and_deployed(self):
        done = importing("complete", messages={"created": [{"uid": "aNeuf", "kind": "asset"}]})
        script = [assets({"uid": "aAutre", "name": "Autre enquête", "asset_type": "survey"}),
                  json_answer({"uid": "iImport", "status": "processing"}, 201), importing(), done,
                  json_answer({"uid": "aNeuf", "name": STOCK_TITLE}),
                  json_answer({"uid": "aNeuf", "has_deployment": False}),
                  json_answer({"backend": "openrosa", "active": True})]

        installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created, installed.deployed), ("aNeuf", True, True))
        self.assertEqual(server.seen, [ASSETS, "/api/v2/imports/", POLL, POLL, "/api/v2/assets/aNeuf/",
                                       "/api/v2/assets/aNeuf/?format=json", "/api/v2/assets/aNeuf/deployment/"])
        upload = server.bodies[1]
        self.assertIn(b'name="library"\r\n\r\nfalse', upload)  # un formulaire, pas un élément de bibliothèque
        self.assertIn(b'filename="mouvement_stock.xlsx"', upload)
        self.assertIn(b"PK\x03\x04", upload)  # un classeur Excel
        self.assertEqual(json.loads(server.bodies[4]), {"name": STOCK_TITLE})
        self.assertEqual(json.loads(server.bodies[6]), {"active": True})

    def test_a_form_this_site_deposited_is_read_by_the_identifier_it_remembers_and_left_alone(self):
        provisioning.remember(get_form("stock"), "aDeja")  # ce site l'a déposé, et aucune liste n'a changé depuis
        script = [json_answer({"uid": "aDeja", "has_deployment": True, "deployment__active": True})]

        installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created, installed.deployed), ("aDeja", False, False))
        self.assertEqual(server.seen, ["/api/v2/assets/aDeja/?format=json"])  # rien à chercher dans le compte

    def test_the_account_is_searched_page_after_page(self):
        further = "http://kobo.exemple/api/v2/assets/?format=json&limit=100&offset=100"
        script = [assets({"uid": "aBloc", "name": STOCK_TITLE, "asset_type": "block"}, following=further),
                  assets({"uid": "aLoin", "name": STOCK_TITLE, "asset_type": "survey"})]

        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                found = provisioning.Account(client).find(get_form("stock"))
            finally:
                client.session.close()

        self.assertEqual(found, "aLoin")  # un élément de bibliothèque du même titre n'est pas un formulaire
        self.assertEqual(server.seen, [ASSETS, "/api/v2/assets/?format=json&limit=100&offset=100"])

    def test_a_form_already_set_is_not_searched_and_is_deployed_if_needed(self):
        script = [json_answer({"uid": "aRegle", "has_deployment": False}), json_answer({"active": True})]
        provisioning.remember(get_form("stock"), "aRegle")

        with self.settings(KOBO_ASSET_UID_STOCK="aRegle"):
            installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created, installed.deployed), ("aRegle", False, True))
        self.assertEqual(server.seen, ["/api/v2/assets/aRegle/?format=json", "/api/v2/assets/aRegle/deployment/"])

    def test_a_file_kobo_refuses_gives_the_reason_of_the_server(self):
        refused = importing("error", messages={"error": "The survey sheet is missing", "error_type": "PyXFormError"})
        script = [assets(), json_answer({"uid": "iImport", "status": "processing"}, 201), refused]

        with self.assertRaisesMessage(KoboError, "The survey sheet is missing"):
            self.install(script)

    def test_an_import_that_never_ends_is_reported(self):
        script = [assets(), json_answer({"uid": "iImport", "status": "processing"}, 201),
                  *[importing() for _ in range(provisioning.IMPORT_TRIES)]]

        with self.assertRaisesMessage(KoboError, "n'a pas fini"):
            self.install(script)

    def test_the_command_needs_a_real_kobotoolbox_and_says_what_to_do_otherwise(self):
        with self.settings(KOBO_MODE="mock"), self.assertRaisesMessage(CommandError, "KOBO_MODE=live"):
            call_command("installer_formulaires_kobo")
        ona = self.settings(KOBO_API="ona", KOBO_URL="https://moda.exemple", KOBO_TOKEN="jeton")
        with ona, self.assertRaisesMessage(CommandError, "export_xlsform"):
            call_command("installer_formulaires_kobo")

    def test_the_command_says_what_it_did_and_leaves_nothing_to_copy(self):
        def installed(account, form, sleep=None, token=None):
            return provisioning.Installed(form, f"a-{form.key}", created=form.key == "stock", deployed=True)

        out = io.StringIO()
        with mock.patch.object(provisioning.Account, "install", installed), \
                self.settings(KOBO_URL="https://kobo.exemple", KOBO_TOKEN="jeton"):
            call_command("installer_formulaires_kobo", stdout=out)

        self.assertNotIn("KOBO_ASSET_UID", out.getvalue())  # la plateforme retient elle-même chaque identifiant
        self.assertIn("Mouvement de stock (site de test) : créé et déployé (a-stock).", out.getvalue())
        self.assertIn("Suivi d'un engagement (site de test) : déjà à jour, et maintenant déployé (a-suivi).", out.getvalue())


class TrialCases(LiveKobo):
    """L'essai de bout en bout, face au Kobo simulé servi par HTTP."""

    def setUp(self):
        super().setUp()
        load_catalogue()
        self.before = MockSubmission.objects.count()

    def failed(self, steps) -> list[str]:
        return [f"{step.label} : {step.detail}" for step in steps if not step.ok]

    def test_the_trial_sends_reads_validates_and_removes_one_submission_per_form(self):
        steps = run_trial(force=True, sleep=no_wait)

        self.assertEqual(self.failed(steps), [])
        self.assertEqual(MockSubmission.objects.count(), self.before)  # rien ne reste dans Kobo
        self.assertEqual((FollowUp.objects.count(), StockMovement.objects.count()), (0, 0))  # ni dans la plateforme
        labels = " | ".join(step.label for step in steps)
        for word in ("envoi", "relecture", "doublon", "photo", "validation", "lecture par la plateforme", "suppression"):
            self.assertIn(word, labels)
        self.assertTrue(KoboExchange.objects.filter(operation__startswith="Essai de liaison", ok=True).exists())

    def test_the_trial_refuses_forms_that_already_hold_submissions(self):
        steps = run_trial(sleep=no_wait)

        self.assertFalse(steps[-1].ok)
        self.assertIn("contient déjà", steps[-1].detail)
        self.assertIn("Suivi d'un engagement", steps[-1].detail)
        self.assertEqual(MockSubmission.objects.count(), self.before)

    def test_the_trial_can_leave_its_submissions_in_kobo(self):
        steps = run_trial(force=True, keep=True, sleep=no_wait)

        self.assertEqual(self.failed(steps), [])
        self.assertEqual(MockSubmission.objects.count(), self.before + 4)

    def test_a_step_that_fails_is_explained_and_the_trial_submission_is_still_removed(self):
        refusal = KoboError("Validation refusée par le serveur.")
        with mock.patch.object(kobo_http.CLIENTS[self.api], "set_validation_status", side_effect=refusal):
            steps = run_trial(force=True, sleep=no_wait)

        failed = self.failed(steps)
        self.assertEqual(len(failed), 4)
        self.assertIn("validation", failed[0])
        self.assertIn("Validation refusée par le serveur.", failed[0])
        self.assertEqual(MockSubmission.objects.count(), self.before)
        self.assertTrue(KoboExchange.objects.filter(operation__startswith="Essai de liaison", ok=False).exists())

    def test_a_server_that_refuses_writes_stops_each_form_at_the_sending(self):
        with self.settings(PUBLIC_MODE=True, KOBO_MOCK_TOKEN="jeton-prive", KOBO_TOKEN="jeton-prive"):
            steps = run_trial(force=True, sleep=no_wait)

        failed = self.failed(steps)
        self.assertEqual(len(failed), 4)
        self.assertIn("envoi", failed[0])
        self.assertIn("droit d'écrire", failed[0])
        self.assertEqual(MockSubmission.objects.count(), self.before)

    def test_the_command_prints_each_step_and_the_verdict(self):
        out = io.StringIO()

        call_command("essayer_kobo", forcer=True, stdout=out)

        self.assertIn("Liaison prouvée", out.getvalue())
        self.assertIn("suppression", out.getvalue())

    def test_the_command_fails_when_a_step_does(self):
        with self.assertRaisesMessage(CommandError, "contient déjà"):
            call_command("essayer_kobo", stdout=io.StringIO())


@override_settings(**LIAISON)
class KoboToolboxTrialTests(KoboToolboxDialect, TrialCases, LiveServerTestCase):
    pass


@override_settings(**LIAISON)
class OnaTrialTests(OnaDialect, TrialCases, LiveServerTestCase):
    pass


@override_settings(KOBO_MODE="mock", DEMO_MODE=True)
class TrialOnlyOnARealServerTests(TestCase):
    def test_the_trial_is_refused_on_the_simulated_kobo(self):
        with self.assertRaisesMessage(CommandError, "KOBO_MODE=live"):
            call_command("essayer_kobo", stdout=io.StringIO())
