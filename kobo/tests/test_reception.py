"""La liaison de production avec Kobo : dépôt des formulaires prêts, réception en direct, essai de bout en bout.

À l'installation, chaque formulaire de ce site reçoit dans Kobo un service REST qui envoie chaque nouvelle soumission
au site, avec la clé de réception. Un formulaire qui n'a encore rien à proposer (aucun engagement, aucun message)
attend : il sera déposé dès que sa liste aura une réponse. Le formulaire des séances SBCC n'attend pas : sans
message clé publié, il ne pose simplement pas la question des messages. Une soumission d'essai arrive au site sans y être gardée.
"""
import io
import json
import os
import stat
import tempfile
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from core import dates
from kobo import http as kobo_http
from kobo import provisioning, sync, trial, xlsform
from kobo.formats import NBSP, STATUS_UIDS, KoboError
from kobo.models import KoboExchange
from kobo.registry import get_form
from kobo.simulation import build_payload
from kobo.tests.scripted import ScriptedServer, json_answer
from kobo.tests.test_trial import no_wait
from kobo.tests.test_xlsform import load_catalogue, load_references
from plans.constants import SECTORS
from plans.models import Cooperative, Market, Partner
from sbcc.models import SbccMessage
from stock.models import StockItem, StockMovement

SITE = "https://site.exemple"
KEY = "cle-de-reception-du-site"
LIVE = {"KOBO_MODE": "live", "KOBO_API": "kobotoolbox", "KOBO_RETRY_BACKOFF": 0}
NO_FORM_SET = {"KOBO_ASSET_UID": "", "KOBO_ASSET_UID_STOCK": "", "KOBO_ASSET_UID_PRIX": "", "KOBO_ASSET_UID_SBCC": ""}
PRODUCTION = {"DEMO_MODE": False, "PUBLIC_URL": SITE, "KOBO_WEBHOOK_TOKEN": KEY, **LIVE, **NO_FORM_SET}
HOOKS = "/api/v2/assets/aStock/hooks/"
WANTED = {"name": provisioning.RECEPTION_NAME, "endpoint": f"{SITE}/api/kobo/stock/", "active": True,
          "export_type": "json", "auth_level": "no_auth", "email_notification": True,
          "settings": {"custom_headers": {"Authorization": f"Token {KEY}"}}}
TRIAL_NOTE = "Essai de liaison 1a2b3c4d"


def hooks(*rows):
    """La liste des services REST d'un formulaire, comme Kobo la donne."""
    return json_answer({"count": len(rows), "next": None, "previous": None, "results": list(rows)})


def deposited(uid="aStock"):
    """Ce que Kobo dit d'un formulaire déposé et déployé par ce site."""
    return json_answer({"uid": uid, "has_deployment": True})


def production_start():
    """Un site de production au premier jour : les coopératives et les listes de travail, ni plan ni message."""
    load_catalogue()
    SbccMessage.objects.all().delete()
    Market.objects.create(code="KAE", name="Kaélé", position=1)
    partner = Partner.objects.create(code="P0", name="Partenaire à désigner")
    Cooperative.objects.create(code="OP-01", name="Coopérative des essais", region="Extrême-Nord",
                               sector=next(iter(SECTORS)), partner=partner)


@override_settings(**PRODUCTION)
class ReceptionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_references()

    def connect(self, script, token=None):
        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                return provisioning.Account(client).connect_reception(get_form("stock"), "aStock", token), server
            finally:
                client.session.close()

    def install(self, script, token=None):
        provisioning.remember(get_form("stock"), "aStock")  # déposé par ce site, et aucune liste n'a changé depuis
        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                return provisioning.Account(client).install(get_form("stock"), sleep=no_wait, token=token), server
            finally:
                client.session.close()

    def test_a_form_without_reception_gets_a_rest_service_towards_the_site(self):
        said, server = self.connect([hooks(), json_answer({"uid": "hNeuf", **WANTED}, 201)])

        self.assertEqual(server.seen, [f"{HOOKS}?format=json", HOOKS])
        self.assertEqual(server.methods, ["GET", "POST"])
        self.assertEqual(json.loads(server.bodies[1]), WANTED)
        self.assertEqual(said, "réception en direct branchée")

    def test_a_reception_already_in_place_is_only_read(self):
        said, server = self.connect([hooks({"uid": "hDeja", **WANTED})])

        self.assertEqual(server.methods, ["GET"])
        self.assertEqual(said, "réception en direct déjà branchée")

    def test_a_reception_with_an_old_key_or_paused_is_put_right(self):
        for old in ({"settings": {"custom_headers": {"Authorization": "Token ancienne-cle"}}}, {"active": False}):
            with self.subTest(old=old):
                said, server = self.connect([hooks({"uid": "hDeja", **WANTED, **old}), json_answer({"uid": "hDeja"})])

                self.assertEqual(server.seen[1], f"{HOOKS}hDeja/")
                self.assertEqual(server.methods, ["GET", "PATCH"])
                self.assertEqual(json.loads(server.bodies[1]), WANTED)
                self.assertEqual(said, "réception en direct remise à jour")

    def test_the_reception_of_another_site_is_left_alone(self):
        other = {**WANTED, "uid": "hTest", "name": "Site de test", "endpoint": "https://test.exemple/api/kobo/stock/"}

        said, server = self.connect([hooks(other), json_answer({"uid": "hNeuf"}, 201)])

        self.assertEqual(server.methods, ["GET", "POST"])
        self.assertEqual(json.loads(server.bodies[1])["endpoint"], f"{SITE}/api/kobo/stock/")
        self.assertEqual(said, "réception en direct branchée")

    def test_a_key_given_by_the_command_is_the_one_sent(self):
        _said, server = self.connect([hooks(), json_answer({"uid": "hNeuf"}, 201)], token="cle-toute-neuve")

        self.assertEqual(json.loads(server.bodies[1])["settings"]["custom_headers"]["Authorization"], "Token cle-toute-neuve")

    def test_without_a_public_https_address_or_a_key_nothing_is_asked_to_kobo(self):
        for changed in ({"PUBLIC_URL": ""}, {"PUBLIC_URL": "http://site.exemple"}, {"KOBO_WEBHOOK_TOKEN": ""}):
            with self.subTest(**changed), self.settings(**changed):
                said, server = self.connect([])

                self.assertEqual((said, server.seen), ("", []))

    def test_the_installation_connects_the_reception_after_the_deployment(self):
        installed, server = self.install([deposited(), hooks(), json_answer({"uid": "hNeuf"}, 201)])

        self.assertEqual(server.seen, ["/api/v2/assets/aStock/?format=json", f"{HOOKS}?format=json", HOOKS])
        self.assertEqual((installed.uid, installed.reception), ("aStock", "réception en direct branchée"))

    def test_a_reception_kobo_refuses_does_not_undo_the_installation(self):
        refused = json_answer({"endpoint": ["Unsecured endpoint is not allowed"]}, 400)

        installed, _server = self.install([deposited(), hooks(), refused])

        self.assertEqual(installed.uid, "aStock")
        self.assertTrue(installed.reception.startswith(f"réception en direct non branchée{NBSP}:"))

    def test_without_a_key_the_installation_leaves_the_rest_services_alone(self):
        with self.settings(KOBO_WEBHOOK_TOKEN=""):
            installed, server = self.install([deposited()])

        self.assertEqual(server.seen, ["/api/v2/assets/aStock/?format=json"])
        self.assertEqual(installed.reception, "")


@override_settings(**PRODUCTION)
class ProductionStartTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        production_start()

    def run_command(self, *arguments, token=KEY):
        """Lance l'installation sans serveur : chaque formulaire prêt est « déposé », avec la clé reçue notée."""
        received = []

        def installed(account, form, sleep=None, token=None):
            received.append((form.key, token))
            return provisioning.Installed(form, f"a-{form.key}", created=True, deployed=True,
                                          reception="réception en direct branchée" if token else "")

        out = io.StringIO()
        with mock.patch.object(provisioning.Account, "install", installed), \
                self.settings(KOBO_URL="https://kobo.exemple", KOBO_TOKEN="jeton", KOBO_WEBHOOK_TOKEN=token):
            call_command("installer_formulaires_kobo", *arguments, stdout=out)
        return out.getvalue(), received

    def test_a_form_this_site_deposited_is_found_by_the_identifier_it_remembers(self):
        form = get_form("stock")
        self.assertEqual(form.live_uid, "")

        provisioning.remember(form, "aDepose")

        self.assertEqual((form.live_uid, form.asset_uid), ("aDepose", "aDepose"))
        with self.settings(KOBO_ASSET_UID_STOCK="aRegle"):
            self.assertEqual(form.live_uid, "aRegle")  # le réglage écrit à la main passe avant

    def test_a_form_never_deposited_is_to_update_once_its_lists_have_answers(self):
        StockItem.objects.all().delete()
        self.assertEqual(sorted(form.key for form in provisioning.forms_to_update()), ["prix", "sbcc"])

        StockItem.objects.create(code="riz_paddy", label="Riz paddy", unit="kg", position=1)

        self.assertEqual(sorted(form.key for form in provisioning.forms_to_update()), ["prix", "sbcc", "stock"])

    def test_the_command_deposits_the_ready_forms_and_says_which_ones_wait(self):
        text, received = self.run_command()

        self.assertEqual(sorted(key for key, _token in received), ["prix", "sbcc", "stock"])
        self.assertIn("OK     Mouvement de stock : créé et déployé (a-stock), réception en direct branchée.", text)
        self.assertIn(f"ATTENTE Suivi d'un engagement : aucune réponse à proposer pour la liste «{NBSP}engagements{NBSP}»",
                      text)
        self.assertIn("dès qu'un plan d'engagement aura ses engagements", text)
        self.assertEqual(text.count("ATTENTE"), 1)
        self.assertNotIn("À copier dans .env", text)  # la plateforme retient elle-même l'identifiant de chaque formulaire

    def test_the_command_creates_the_reception_key_in_the_settings_file_without_showing_it(self):
        with tempfile.TemporaryDirectory() as folder:
            env = Path(folder) / ".env"
            env.write_text("SECRET_KEY=garde\nKOBO_TOKEN=jeton\n", encoding="utf-8")

            text, received = self.run_command("--fichier", str(env), token="")

            lines = env.read_text(encoding="utf-8").splitlines()
            mode = stat.S_IMODE(env.stat().st_mode)
        written = [line.split("=", 1)[1] for line in lines if line.startswith("KOBO_WEBHOOK_TOKEN=")]
        self.assertEqual(len(written), 1)
        self.assertGreaterEqual(len(written[0]), 40)
        self.assertIn("SECRET_KEY=garde", lines)
        self.assertEqual({token for _key, token in received}, {written[0]})
        self.assertNotIn(written[0], text)
        self.assertIn("Rechargez le site", text)
        if os.name != "nt":  # sous Windows, le dossier du compte protège le fichier
            self.assertEqual(mode, 0o600)

    def test_a_reception_key_already_set_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            env = Path(folder) / ".env"
            env.write_text(f"KOBO_WEBHOOK_TOKEN={KEY}\n", encoding="utf-8")

            text, received = self.run_command("--fichier", str(env))

            self.assertEqual(env.read_text(encoding="utf-8"), f"KOBO_WEBHOOK_TOKEN={KEY}\n")
        self.assertEqual({token for _key, token in received}, {KEY})
        self.assertNotIn("Rechargez le site", text)

    def test_without_key_nor_settings_file_the_command_says_how_to_connect_the_reception(self):
        text, received = self.run_command(token="")

        self.assertEqual({token for _key, token in received}, {""})
        self.assertIn("Réception en direct non branchée", text)
        self.assertIn("--fichier", text)

    def test_without_a_public_https_address_no_key_is_created(self):
        with tempfile.TemporaryDirectory() as folder, self.settings(PUBLIC_URL="http://127.0.0.1:8000"):
            env = Path(folder) / ".env"
            env.write_text("SECRET_KEY=garde\n", encoding="utf-8")

            text, _received = self.run_command("--fichier", str(env), token="")

            self.assertEqual(env.read_text(encoding="utf-8"), "SECRET_KEY=garde\n")
        self.assertIn("PUBLIC_URL", text)


class FakeKobo:
    """Un serveur Kobo réduit à ce que l'essai lui demande. À chaque soumission nouvelle, il la transmet au site comme
    son service REST le ferait, sauf si `delivers` est faux."""

    def __init__(self, delivers=True):
        self.rows, self.delivers, self.client = [], delivers, Client()

    def submit(self, form, payload, attachments=()):
        if any(row[trial.INSTANCE] == payload[trial.INSTANCE] for row in self.rows):
            return  # une soumission déjà reçue n'est pas doublée
        row = {**payload, "_id": 500 + len(self.rows), "_attachments": [], "_validation_status": {}}
        self.rows.append(row)
        if self.delivers:
            answer = self.client.post(f"/api/kobo/{form.key}/", json.dumps(row), content_type="application/json",
                                      headers={"Authorization": f"Token {KEY}"})
            assert answer.status_code == 200, answer.content

    def fetch_all(self, form):
        return [dict(row) for row in self.rows]

    def set_validation_status(self, form, kobo_id, status, username):
        for row in self.rows:
            if row["_id"] == kobo_id:
                row["_validation_status"] = {"uid": STATUS_UIDS[status]}

    def delete_submission(self, form, kobo_id):
        self.rows = [row for row in self.rows if row["_id"] != kobo_id]


class StaticSource:
    """Un Kobo qui rend toujours les mêmes soumissions."""

    def __init__(self, rows):
        self.rows = rows

    def fetch_all(self):
        return list(self.rows)


@override_settings(**PRODUCTION)
class TrialReceptionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_references()

    def post(self, payload):
        return self.client.post("/api/kobo/stock/", json.dumps(payload), content_type="application/json",
                                headers={"Authorization": f"Token {KEY}"})

    def payload(self, note, kobo_id):
        spec = get_form("stock")
        answers = xlsform.sample_answers(xlsform.definition(spec), "2026-12-01", note=note)
        return build_payload(spec, "agent.b", answers, kobo_id=kobo_id)

    def test_a_trial_submission_reaches_the_site_but_is_not_kept(self):
        answer = self.post(self.payload(TRIAL_NOTE, 4242))

        self.assertEqual((answer.status_code, answer.json()["resultat"]), (200, "essai"))
        self.assertFalse(StockMovement.objects.exists())
        record = KoboExchange.objects.get(direction=KoboExchange.RECEIVE)
        self.assertEqual((record.form, record.operation, record.ok), ("stock", trial.RECEIVED, True))
        self.assertIn("4242", record.detail)

    def test_a_real_submission_that_speaks_of_a_trial_is_kept(self):
        answer = self.post(self.payload("Essai de liaison prévu lundi", 4243))

        self.assertEqual((answer.status_code, answer.json()["resultat"]), (201, "created"))
        self.assertTrue(StockMovement.objects.filter(kobo_id=4243).exists())

    def test_a_trial_submission_left_in_kobo_is_never_imported_by_a_sync(self):
        """Un essai interrompu peut laisser sa soumission dans Kobo : la synchronisation la laisse de côté."""
        rows = [self.payload(TRIAL_NOTE, 4246), self.payload("Livraison du 1er décembre", 4247)]

        run = sync.run_sync(source=StaticSource(rows), form="stock")

        self.assertFalse(StockMovement.objects.filter(kobo_id=4246).exists())
        self.assertTrue(StockMovement.objects.filter(kobo_id=4247).exists())
        self.assertEqual((run.received, run.created), (1, 1))

    def test_the_trial_waits_until_the_site_has_received_its_submission(self):
        since = dates.now()
        self.post(self.payload(TRIAL_NOTE, 4244))

        detail = trial.wait_for_reception(get_form("stock"), 4244, since, sleep=no_wait)

        self.assertIn("4244", detail)

    def test_a_trial_submission_that_never_reaches_the_site_is_reported(self):
        waits = []

        with self.assertRaisesMessage(KoboError, "Services REST"):
            trial.wait_for_reception(get_form("stock"), 4245, dates.now(), sleep=waits.append)

        self.assertEqual(len(waits), trial.RECEPTION_TRIES - 1)

    def test_the_trial_proves_the_reception_then_leaves_nothing_behind(self):
        kobo = FakeKobo()

        steps = trial._FormTrial(kobo, get_form("stock"), no_wait).run(keep=False)

        self.assertEqual([step.ok for step in steps], [True] * len(steps), [step.detail for step in steps])
        self.assertIn(f"Mouvement de stock{NBSP}: réception en direct", [step.label for step in steps])
        self.assertEqual((kobo.rows, StockMovement.objects.count()), ([], 0))

    def test_a_reception_that_does_not_come_fails_the_trial_and_the_submission_is_still_removed(self):
        kobo = FakeKobo(delivers=False)

        steps = trial._FormTrial(kobo, get_form("stock"), no_wait).run(keep=False)

        failed = [step for step in steps if not step.ok]
        self.assertEqual([step.label for step in failed], [f"Mouvement de stock{NBSP}: réception en direct"])
        self.assertEqual(steps[-1].label, f"Mouvement de stock{NBSP}: suppression")
        self.assertEqual(kobo.rows, [])

    def test_without_reception_the_trial_does_not_wait_for_it(self):
        with self.settings(KOBO_WEBHOOK_TOKEN=""):
            steps = trial._FormTrial(FakeKobo(delivers=False), get_form("stock"), no_wait).run(keep=False)

        self.assertTrue(all(step.ok for step in steps))
        self.assertNotIn(f"Mouvement de stock{NBSP}: réception en direct", [step.label for step in steps])


@override_settings(**PRODUCTION)
class TrialOnDepositedFormsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        production_start()
        for key in ("stock", "prix"):
            provisioning.remember(get_form(key), f"a-{key}")

    def test_the_trial_is_made_on_the_forms_in_kobo_and_names_those_that_wait(self):
        tried = []
        kobo = mock.Mock(check=lambda forms: [])

        with mock.patch.object(trial, "get_kobo", return_value=kobo), \
                mock.patch.object(trial, "_trials", side_effect=lambda kobo, forms, *rest: tried.extend(forms) or []):
            steps = trial.run_trial(sleep=no_wait)

        self.assertEqual(sorted(form.key for form in tried), ["prix", "stock"])
        waiting = [step for step in steps if step.label.endswith(f"{NBSP}: en attente")]
        self.assertEqual(sorted(step.label for step in waiting),
                         [f"Suivi d'un engagement{NBSP}: en attente", f"Séance SBCC{NBSP}: en attente"])
        self.assertTrue(all(step.ok for step in steps))

    def test_with_no_form_in_kobo_the_trial_says_what_to_do_first(self):
        from kobo.models import DeployedForm

        DeployedForm.objects.all().delete()

        with mock.patch.object(trial, "get_kobo", return_value=mock.Mock(check=lambda forms: [])):
            steps = trial.run_trial(sleep=no_wait)

        self.assertFalse(steps[-1].ok)
        self.assertIn("installer_formulaires_kobo", steps[-1].detail)
