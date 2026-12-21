"""Chaque site a ses propres formulaires dans Kobo, et les met à jour quand une de ses listes change.

Un site de test et un site de production peuvent partager le même compte Kobo : leurs formulaires ne portent pas le
même titre, et aucun des deux ne touche à ceux de l'autre.
"""
import io
import json
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from openpyxl import load_workbook

from core import permissions as perms
from kobo import http as kobo_http
from kobo import provisioning, todo, xlsform
from kobo.formats import KoboError
from kobo.models import DeployedForm, KoboExchange
from kobo.registry import get_form
from kobo.tests.scripted import ScriptedServer, json_answer
from kobo.tests.test_kobo import make_user
from kobo.tests.test_trial import ASSETS, POLL, assets, importing, no_wait
from kobo.tests.test_xlsform import load_catalogue, load_references
from stock.models import StockItem

PLAIN = "Mouvement de stock"
TEST = "Mouvement de stock (site de test)"
STARTED = json_answer({"uid": "iImport", "status": "processing"}, 201)
NO_FORM_SET = {"KOBO_ASSET_UID": "", "KOBO_ASSET_UID_STOCK": "", "KOBO_ASSET_UID_PRIX": "", "KOBO_ASSET_UID_SBCC": ""}
LIVE = {"KOBO_MODE": "live", "KOBO_API": "kobotoolbox", "KOBO_RETRY_BACKOFF": 0}
ALL_SET = {"KOBO_URL": "https://kobo.exemple", "KOBO_TOKEN": "jeton", "KOBO_ASSET_UID": "aSuivi",
           "KOBO_ASSET_UID_STOCK": "aStock", "KOBO_ASSET_UID_PRIX": "aPrix", "KOBO_ASSET_UID_SBCC": "aSbcc"}


def state(uid, name, count=0, version="v1", deployed="v1"):
    """Ce que Kobo dit d'un formulaire : son titre, ses soumissions, sa version et celle qui est déployée."""
    return json_answer({"uid": uid, "name": name, "has_deployment": deployed is not None,
                        "deployment__submission_count": count, "version_id": version, "deployed_version_id": deployed})


def replaced(uid):
    return importing("complete", messages={"updated": [{"uid": uid, "kind": "asset"}]})


def add_an_item():
    StockItem.objects.create(code="mais", label="Maïs", unit="kg", position=3)


class TitleTests(SimpleTestCase):
    def test_a_test_site_says_so_in_the_title_of_its_kobo_forms(self):
        with self.settings(DEMO_MODE=True):
            form = get_form("stock")
            self.assertEqual((form.kobo_title, form.other_site_title), (TEST, PLAIN))

    def test_a_production_site_keeps_the_plain_title(self):
        with self.settings(DEMO_MODE=False):
            form = get_form("stock")
            self.assertEqual((form.kobo_title, form.other_site_title), (PLAIN, TEST))


@override_settings(DEMO_MODE=False, **LIVE, **NO_FORM_SET)
class OwnFormsTests(TestCase):
    """Le formulaire des stocks face au compte Kobo ; les trois autres formulaires de ce site y sont déjà, à jour."""

    @classmethod
    def setUpTestData(cls):
        load_references()
        for key in ("suivi", "prix", "sbcc"):
            provisioning.remember(get_form(key), f"a-{key}")

    def install(self, script):
        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                return provisioning.Account(client).install(get_form("stock"), sleep=no_wait), server
            finally:
                client.session.close()

    def refused(self, script, reason):
        with ScriptedServer(script) as server:
            client = kobo_http.KoboToolboxClient(server.url, "jeton")
            try:
                with self.assertRaisesMessage(KoboError, reason):
                    provisioning.Account(client).install(get_form("stock"), sleep=no_wait)
            finally:
                client.session.close()
        return server

    def test_the_phone_shows_the_title_of_this_site(self):
        for test_site, title in ((False, PLAIN), (True, TEST)):
            with self.settings(DEMO_MODE=test_site):
                book = load_workbook(io.BytesIO(xlsform.workbook_bytes(xlsform.definition(get_form("stock")))))
                self.assertEqual(book["settings"]["A2"].value, title)

    def test_an_empty_form_found_by_its_title_takes_the_lists_of_this_site(self):
        script = [assets({"uid": "aDeja", "name": PLAIN, "asset_type": "survey"}), state("aDeja", PLAIN),
                  STARTED, replaced("aDeja"), json_answer({"uid": "aDeja", "name": PLAIN}),
                  state("aDeja", PLAIN, version="v2"), json_answer({"active": True, "version_id": "v2"}),
                  state("aDeja", PLAIN, version="v2", deployed="v2")]

        installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created, installed.updated, installed.deployed),
                         ("aDeja", False, True, True))
        self.assertEqual(server.seen, [ASSETS, "/api/v2/assets/aDeja/?format=json", "/api/v2/imports/", POLL,
                                       "/api/v2/assets/aDeja/", "/api/v2/assets/aDeja/?format=json",
                                       "/api/v2/assets/aDeja/deployment/", "/api/v2/assets/aDeja/?format=json"])
        self.assertEqual(server.methods, ["GET", "GET", "POST", "GET", "PATCH", "GET", "PATCH", "GET"])
        upload = server.bodies[2]
        self.assertIn(b'name="destination"', upload)  # le fichier remplace ce formulaire, il n'en crée pas un autre
        self.assertIn(f"{server.url}/api/v2/assets/aDeja/".encode(), upload)
        self.assertEqual(json.loads(server.bodies[4]), {"name": PLAIN})
        self.assertEqual(json.loads(server.bodies[6]), {"active": True, "version_id": "v2"})  # la version déposée

    def test_a_form_with_the_same_title_that_holds_submissions_is_not_overwritten(self):
        script = [assets({"uid": "aAutre", "name": PLAIN, "asset_type": "survey"}), state("aAutre", PLAIN, count=12)]

        server = self.refused(script, "KOBO_ASSET_UID_STOCK")

        self.assertEqual(server.methods, ["GET", "GET"])  # rien n'a été écrit dans Kobo
        self.assertFalse(DeployedForm.objects.filter(form="stock").exists())

    def test_the_refusal_names_the_form_and_its_submissions(self):
        script = [assets({"uid": "aAutre", "name": PLAIN, "asset_type": "survey"}), state("aAutre", PLAIN, count=12)]

        self.refused(script, "«\u00a0Mouvement de stock\u00a0» avec 12 soumissions")

    def test_production_never_touches_the_form_of_a_test_site(self):
        script = [state("aEssai", TEST, count=3), assets({"uid": "aEssai", "name": TEST, "asset_type": "survey"}),
                  STARTED, importing("complete", messages={"created": [{"uid": "aProd", "kind": "asset"}]}),
                  json_answer({"uid": "aProd", "name": PLAIN}), state("aProd", PLAIN, deployed=None),
                  json_answer({"active": True}), state("aProd", PLAIN)]

        with self.settings(KOBO_ASSET_UID_STOCK="aEssai"):
            installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created), ("aProd", True))
        self.assertEqual([path for path in server.seen if "aEssai" in path], ["/api/v2/assets/aEssai/?format=json"])
        self.assertNotIn(b'name="destination"', server.bodies[2])
        self.assertEqual(json.loads(server.bodies[4]), {"name": PLAIN})

    def test_a_test_site_never_touches_the_form_of_production(self):
        """Le cas de l'essai sur l'ordinateur : il garde l'identifiant d'un formulaire que la production a repris."""
        script = [state("aProd", PLAIN, count=40), assets({"uid": "aProd", "name": PLAIN, "asset_type": "survey"}),
                  STARTED, importing("complete", messages={"created": [{"uid": "aEssai", "kind": "asset"}]}),
                  json_answer({"uid": "aEssai", "name": TEST}), state("aEssai", TEST, deployed=None),
                  json_answer({"active": True}), state("aEssai", TEST)]

        with self.settings(DEMO_MODE=True, KOBO_ASSET_UID_STOCK="aProd"):
            installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.created), ("aEssai", True))
        self.assertEqual([path for path in server.seen if "aProd" in path], ["/api/v2/assets/aProd/?format=json"])
        self.assertEqual(json.loads(server.bodies[4]), {"name": TEST})

    def test_a_form_of_this_site_is_updated_when_a_list_changes_even_with_submissions(self):
        form = get_form("stock")
        script = [state("aProd", PLAIN, count=40), STARTED, replaced("aProd"), json_answer({"uid": "aProd"}),
                  state("aProd", PLAIN, count=40, version="v2"), json_answer({"active": True, "version_id": "v2"}),
                  state("aProd", PLAIN, count=40, version="v2", deployed="v2")]

        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            provisioning.remember(form, "aProd")
            self.assertEqual(provisioning.forms_to_update(), [])
            add_an_item()
            self.assertEqual(provisioning.forms_to_update(), [form])
            installed, server = self.install(script)
            still_to_update = provisioning.forms_to_update()

        self.assertEqual((installed.created, installed.updated, installed.deployed), (False, True, True))
        self.assertEqual(server.methods, ["GET", "POST", "GET", "PATCH", "GET", "PATCH", "GET"])
        self.assertIn("Maïs (kg)", _choices(server.bodies[1]))
        self.assertEqual(still_to_update, [])

    def test_a_form_already_up_to_date_is_only_read(self):
        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            provisioning.remember(get_form("stock"), "aProd")
            installed, server = self.install([state("aProd", PLAIN, count=40)])

        self.assertEqual((installed.uid, installed.created, installed.updated, installed.deployed),
                         ("aProd", False, False, False))
        self.assertEqual(server.methods, ["GET"])

    def test_a_form_set_by_hand_receives_the_lists_of_this_site_at_the_first_installation(self):
        script = [state("aMain", PLAIN, count=7), STARTED, replaced("aMain"), json_answer({"uid": "aMain"}),
                  state("aMain", PLAIN, count=7, version="v2"), json_answer({"active": True}),
                  state("aMain", PLAIN, count=7, version="v2", deployed="v2")]

        with self.settings(KOBO_ASSET_UID_STOCK="aMain"):
            installed, server = self.install(script)

        self.assertEqual((installed.uid, installed.updated), ("aMain", True))
        self.assertEqual((server.seen[-2], server.methods[-2]), ("/api/v2/assets/aMain/deployment/", "PATCH"))
        self.assertEqual(DeployedForm.objects.get(form="stock").uid, "aMain")

    def test_a_failure_before_the_end_leaves_the_form_to_update(self):
        """L'envoi a réussi mais pas le déploiement : la fois suivante, la plateforme recommence."""
        script = [state("aProd", PLAIN), STARTED, replaced("aProd"), json_answer({"uid": "aProd"}),
                  state("aProd", PLAIN, version="v2"), json_answer({"detail": "panne"}, 500)]

        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            with ScriptedServer(script) as server:
                client = kobo_http.KoboToolboxClient(server.url, "jeton")
                try:
                    with self.assertRaises(Exception):
                        provisioning.Account(client).install(get_form("stock"), sleep=no_wait)
                finally:
                    client.session.close()
            self.assertEqual(provisioning.forms_to_update(), [get_form("stock")])

    def test_a_server_that_makes_a_copy_instead_of_replacing_is_reported(self):
        script = [state("aProd", PLAIN), STARTED,
                  importing("complete", messages={"created": [{"uid": "aCopie", "kind": "asset"}]})]

        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            self.refused(script, "au lieu de remplacer")

    def test_a_deployment_that_keeps_the_old_version_in_service_is_reported(self):
        script = [state("aProd", PLAIN), STARTED, replaced("aProd"), json_answer({"uid": "aProd"}),
                  state("aProd", PLAIN, version="v2"), json_answer({"active": True, "version_id": "v2"}),
                  state("aProd", PLAIN, version="v2", deployed="v1")]

        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            self.refused(script, "n'a pas mis en service")
            still_to_update = provisioning.forms_to_update()

        self.assertEqual(still_to_update, [get_form("stock")])  # la fois suivante, la plateforme recommence

    def test_a_version_kobo_does_not_name_cannot_be_deployed_blindly(self):
        script = [state("aProd", PLAIN), STARTED, replaced("aProd"), json_answer({"uid": "aProd"}),
                  json_answer({"uid": "aProd", "name": PLAIN, "has_deployment": True})]

        with self.settings(KOBO_ASSET_UID_STOCK="aProd"):
            server = self.refused(script, "Réponse inattendue")

        self.assertNotIn("/api/v2/assets/aProd/deployment/", server.seen)

    def test_the_command_says_what_it_did_for_each_form(self):
        def installed(account, form, sleep=None, token=None):
            return provisioning.Installed(form, f"a-{form.key}", created=form.key == "stock", deployed=form.key != "prix",
                                          updated=form.key == "suivi")

        out = io.StringIO()
        with mock.patch.object(provisioning.Account, "install", installed), \
                self.settings(KOBO_URL="https://kobo.exemple", KOBO_TOKEN="jeton"):
            call_command("installer_formulaires_kobo", stdout=out)

        self.assertIn("Mouvement de stock : créé et déployé (a-stock)", out.getvalue())
        self.assertIn("Suivi d'un engagement : mis à jour et redéployé (a-suivi)", out.getvalue())
        self.assertIn("Relevé de prix : déjà à jour (a-prix)", out.getvalue())
        self.assertNotIn("À copier dans .env", out.getvalue())


def _choices(upload: bytes) -> list[str]:
    """Les réponses possibles écrites dans le classeur envoyé à Kobo. L'envoi a plusieurs parties : le classeur, un
    fichier zip, va de sa première entrée à la fin de son répertoire."""
    start, end = upload.index(b"PK\x03\x04"), upload.rindex(b"PK\x05\x06") + 22
    book = load_workbook(io.BytesIO(upload[start:end]))
    return [str(row[2]) for row in book["choices"].iter_rows(min_row=2, values_only=True)]


@override_settings(DEMO_MODE=False, **LIVE, **NO_FORM_SET)
class EmptySiteTests(TestCase):
    """Un site de production tout neuf : les listes de travail sont là, pas encore les coopératives."""

    @classmethod
    def setUpTestData(cls):
        load_catalogue()

    def test_a_list_without_any_answer_is_named(self):
        lists = {key: xlsform.empty_lists(xlsform.definition(get_form(key))) for key in ("stock", "suivi", "prix")}

        self.assertEqual(lists, {"stock": ["cooperatives"], "suivi": ["cooperatives", "engagements"], "prix": ["marches"]})

    def test_without_any_cooperative_nothing_is_sent_and_the_message_says_what_to_do(self):
        with ScriptedServer([]) as server, self.settings(KOBO_URL=server.url, KOBO_TOKEN="jeton"):
            with self.assertRaisesMessage(CommandError, "importez d'abord les coopératives"):
                call_command("installer_formulaires_kobo")

        self.assertEqual(server.seen, [])

    def test_the_message_about_cooperatives_is_said_once(self):
        problems = provisioning.not_ready([get_form(key) for key in ("stock", "suivi", "sbcc")])

        self.assertEqual(len(problems), 1)
        self.assertIn("Aucune coopérative", problems[0])


@override_settings(DEMO_MODE=False, **LIVE, **ALL_SET)
class PageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_references()
        cls.team = make_user("suivi.essai", perms.SUIVI)

    def setUp(self):
        for key, uid in (("suivi", "aSuivi"), ("stock", "aStock"), ("prix", "aPrix"), ("sbcc", "aSbcc")):
            provisioning.remember(get_form(key), uid)
        self.client.force_login(self.team)

    def sent(self, account, form, sleep=None):
        provisioning.remember(form, form.live_uid)
        return provisioning.Installed(form, form.live_uid, created=False, deployed=True, updated=True)

    def test_nothing_is_asked_while_kobo_has_the_lists_of_this_site(self):
        page = self.client.get("/synchronisation/")

        self.assertNotContains(page, "/synchronisation/formulaires/")
        self.assertEqual(todo.for_user(self.team), [])

    def test_the_page_names_the_forms_to_update_and_offers_the_button(self):
        add_an_item()

        page = self.client.get("/synchronisation/")

        self.assertContains(page, "1 formulaire à mettre à jour dans Kobo")
        self.assertContains(page, "Mouvement de stock")
        self.assertContains(page, 'action="/synchronisation/formulaires/"')
        self.assertContains(page, "Mettre à jour les formulaires dans Kobo")

    def test_the_home_reminds_the_team_of_the_forms_to_update(self):
        add_an_item()

        reminders = todo.for_user(self.team)

        self.assertEqual([(item.text, item.url) for item in reminders],
                         [("1 formulaire Kobo à mettre à jour", "/synchronisation/")])
        self.assertEqual(todo.for_user(make_user("agent.essai", perms.AGENT)), [])

    def test_the_button_sends_only_the_changed_forms_and_says_so(self):
        add_an_item()

        with mock.patch.object(provisioning.Account, "install", autospec=True, side_effect=self.sent) as install:
            page = self.client.post("/synchronisation/formulaires/", follow=True)

        self.assertEqual([call.args[1].key for call in install.call_args_list], ["stock"])
        self.assertContains(page, "1 formulaire mis à jour dans Kobo")
        self.assertNotContains(page, 'action="/synchronisation/formulaires/"')
        written = KoboExchange.objects.get(operation__startswith="Mise à jour du formulaire")
        self.assertEqual((written.direction, written.form, written.ok, written.user), (KoboExchange.WRITE, "stock", True, self.team))

    def test_a_form_created_under_a_new_identifier_says_which_setting_to_write(self):
        """Le formulaire réglé était celui d'un autre site : ce site a créé le sien, sous un autre identifiant."""
        add_an_item()

        def created(account, form, sleep=None):
            return provisioning.Installed(form, "aNouveau", created=True, deployed=True)

        with mock.patch.object(provisioning.Account, "install", created):
            page = self.client.post("/synchronisation/formulaires/", follow=True)

        self.assertContains(page, "KOBO_ASSET_UID_STOCK=aNouveau")

    def test_a_refusal_of_kobo_is_shown_and_kept_in_the_journal(self):
        add_an_item()

        with mock.patch.object(provisioning.Account, "install", side_effect=KoboError("Kobo a refusé le fichier.")):
            page = self.client.post("/synchronisation/formulaires/", follow=True)

        self.assertContains(page, "Kobo a refusé le fichier.")
        self.assertContains(page, 'action="/synchronisation/formulaires/"')  # le bouton reste : rien n'est à jour
        self.assertFalse(KoboExchange.objects.get(operation__startswith="Mise à jour du formulaire").ok)

    def test_a_network_failure_is_explained_without_a_crash(self):
        import requests

        add_an_item()

        with mock.patch.object(provisioning.Account, "install", side_effect=requests.ConnectionError("coupé")):
            page = self.client.post("/synchronisation/formulaires/", follow=True)

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Formulaires non mis à jour dans Kobo")

    def test_only_the_teams_that_synchronise_may_update_the_forms(self):
        self.assertEqual(self.client.get("/synchronisation/formulaires/").status_code, 405)
        self.client.force_login(make_user("lecteur.essai", perms.LECTEUR))
        with mock.patch.object(provisioning.Account, "install") as install:
            answer = self.client.post("/synchronisation/formulaires/")

        self.assertEqual(answer.status_code, 403)
        install.assert_not_called()

    def test_the_simulated_kobo_has_no_form_to_update(self):
        add_an_item()

        with self.settings(KOBO_MODE="mock"), mock.patch.object(provisioning.Account, "install") as install:
            to_update = provisioning.forms_to_update()
            page = self.client.get("/synchronisation/")
            self.client.post("/synchronisation/formulaires/")

        self.assertEqual(to_update, [])
        self.assertNotContains(page, "/synchronisation/formulaires/")
        install.assert_not_called()

    def test_forms_deposited_by_hand_in_moda_are_not_followed(self):
        add_an_item()

        with self.settings(KOBO_API="ona"):
            self.assertEqual(provisioning.forms_to_update(), [])

    def test_a_form_this_site_never_sent_is_to_update(self):
        DeployedForm.objects.filter(form="prix").delete()

        self.assertEqual([form.key for form in provisioning.forms_to_update()], ["prix"])

    def test_the_button_refuses_an_empty_list_before_any_sending(self):
        StockItem.objects.all().delete()

        with mock.patch.object(provisioning.Account, "install") as install:
            page = self.client.post("/synchronisation/formulaires/", follow=True)

        install.assert_not_called()
        self.assertContains(page, "aucune réponse à proposer")
