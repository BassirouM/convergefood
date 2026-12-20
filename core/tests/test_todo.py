"""En tête de l'accueil, ce que chaque compte a à faire, rassemblé depuis la plateforme et ses modules."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core import modules
from core.demo import run_demo_setup
from core.models import AccessRequest
from plans import declarations, services
from plans.models import Commitment, ProgressDeclaration

NBSP = "\u00a0"
WAITING = "ESP-07"


def account(username):
    return get_user_model().objects.get(username=username)


def items(username):
    return modules.todo_items(account(username))


def texts(username):
    return [item.text for item in items(username)]


@override_settings(DEMO_MODE=True)
class TodoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_cooperative_sees_its_member_request_and_its_waiting_declaration(self):
        found = {item.text: item for item in items("coop.esp")}

        request = found["1 demande d'accès d'un membre à traiter"]
        waiting = found["1 déclaration attend la vérification de la coordination"]
        self.assertEqual((request.url, request.action), ("/acces/", True))
        self.assertEqual((waiting.url, waiting.action), ("/ma-cooperative/plan/", False))

    def test_the_cooperative_is_told_its_late_commitments_not_yet_declared(self):
        commitments = Commitment.objects.filter(plan__cooperative__code="ESP")
        declared = set(ProgressDeclaration.objects.filter(status=ProgressDeclaration.PENDING)
                       .values_list("commitment_id", flat=True))
        late = [pk for pk, status in services.statuses_for(commitments).items()
                if status.category == services.LATE and pk not in declared]

        self.assertTrue(late, "la démonstration a des engagements en retard")
        self.assertIn(modules.counted(len(late), f"1 engagement en retard{NBSP}: déclarez son avancement",
                                      f"engagements en retard{NBSP}: déclarez leur avancement"), texts("coop.esp"))

    def test_a_single_late_commitment_opens_its_declaration_form(self):
        late_item = next(item for item in items("coop.esp") if "en retard" in item.text)
        commitments = Commitment.objects.filter(plan__cooperative__code="ESP")
        late = [commitment for commitment in commitments
                if services.statuses_for([commitment])[commitment.pk].category == services.LATE]

        self.assertEqual(len(late), 1, "Espoir a un seul engagement en retard dans la démonstration")
        self.assertEqual(late_item.url, f"/engagements/{late[0].code}/declarer/")  # un appui de moins
        self.client.force_login(account("coop.esp"))
        self.assertContains(self.client.get(late_item.url), 'name="state"')  # le formulaire s'ouvre

    def test_a_declaration_sent_back_asks_the_cooperative_to_declare_again(self):
        pending = ProgressDeclaration.objects.get(commitment__code=WAITING, status=ProgressDeclaration.PENDING)
        declarations.send_back(pending, account("suivi.maroua"), "Joignez le bon de livraison.")

        found = [item for item in items("coop.esp") if item.text.startswith("Déclaration renvoyée")]

        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].url, found[0].action), (f"/engagements/{WAITING}/", True))
        self.assertNotIn("1 déclaration attend la vérification de la coordination", texts("coop.esp"))

    def test_the_pam_is_asked_to_verify(self):
        for username in ("suivi.maroua", "admin"):
            with self.subTest(username=username):
                found = {item.text: item for item in items(username)}

                verify = found["1 déclaration d'avancement à vérifier"]
                self.assertEqual((verify.url, verify.action), ("/declarations/", True))

    def test_another_partner_is_not_told(self):
        self.assertFalse([text for text in texts("agent.a") if "déclaration" in text])

    def test_the_agent_is_told_without_being_asked(self):
        found = {item.text: item for item in items("agent.b")}

        told = found["1 déclaration d'avancement attend la vérification de la coordination"]
        self.assertFalse(told.action)

    def test_the_super_administrator_sees_every_member_request(self):
        waiting = AccessRequest.objects.filter(status=AccessRequest.PENDING).count()

        self.assertIn(modules.counted(waiting, "1 demande d'accès d'un membre à traiter",
                                      "demandes d'accès de membres à traiter"), texts("admin"))

    def test_the_pam_is_asked_to_validate_the_visits_received_from_kobo(self):
        from kobo.module import visits_to_validate

        waiting = visits_to_validate(account("suivi.maroua"))
        expected = modules.counted(waiting, "1 visite de suivi à valider", "visites de suivi à valider")

        self.assertGreater(waiting, 0)
        for username in ("suivi.maroua", "admin"):
            with self.subTest(username=username):
                found = {item.url: item for item in items(username)}
                self.assertEqual((found["/kobo/validation/"].text, found["/kobo/validation/"].action), (expected, True))
        for username in ("agent.b", "agence.fao", "coop.esp"):
            with self.subTest(username=username):
                self.assertNotIn("/kobo/validation/", [item.url for item in items(username)])

    def test_a_member_has_nothing_to_do(self):
        self.assertEqual(texts("membre.esp"), [])

    def test_actions_come_before_information(self):
        for username in ("coop.esp", "admin", "suivi.maroua", "agent.b"):
            with self.subTest(username=username):
                flags = [item.action for item in items(username)]

                self.assertEqual(flags, sorted(flags, reverse=True))


@override_settings(DEMO_MODE=True)
class TodoPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_cooperative_home_opens_on_what_to_do(self):
        self.client.force_login(account("coop.esp"))

        page = self.client.get("/ma-cooperative/").content.decode()

        self.assertIn('id="h-a-faire">À faire</h2>', page)
        self.assertLess(page.index("h-a-faire"), page.index("h-fiche"))
        self.assertIn('href="/acces/"', page.split('id="h-a-faire"', 1)[1].split("</section>", 1)[0])

    def test_the_staff_home_opens_on_what_to_do(self):
        self.client.force_login(account("suivi.maroua"))

        page = self.client.get("/")

        self.assertContains(page, 'id="h-a-faire">À traiter</h2>')
        self.assertContains(page, "1 déclaration d&#x27;avancement à vérifier")  # texte du module : apostrophe échappée

    def test_the_member_request_is_said_once_on_the_cooperative_home(self):
        self.client.force_login(account("coop.esp"))

        home = self.client.get("/ma-cooperative/").content.decode()
        plan = self.client.get("/ma-cooperative/plan/").content.decode()

        self.assertIn('id="h-a-faire"', home)  # la demande y figure : pas de bandeau en plus
        self.assertNotIn("Voir les demandes", home)
        self.assertIn("Voir les demandes", plan)  # ailleurs, le bandeau reste

    def test_a_reader_without_tasks_gets_no_empty_list(self):
        self.client.force_login(account("agence.fao"))

        self.assertNotContains(self.client.get("/"), "h-a-faire")

    def test_a_member_who_only_reads_gets_no_list(self):
        self.client.force_login(account("membre.esp"))

        self.assertNotContains(self.client.get("/ma-cooperative/"), "h-a-faire")

    def test_nothing_to_do_is_said_plainly(self):
        from django.template.loader import render_to_string

        html = render_to_string("core/_a_faire.html", {"todo": []})

        self.assertIn("Rien à faire pour l'instant&nbsp;: tout est à jour.", html)


@override_settings(DEMO_MODE=True)
class PhoneTabsTests(TestCase):
    """Cinq onglets au plus en bas de l'écran du téléphone ; les suivants passent sous « Plus »."""

    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_the_phone_bar_keeps_five_tabs_and_plus_takes_the_others(self):
        from core.tests.test_pluggable import context_for

        context = context_for(account("coop.esp"), "/ma-cooperative/")

        self.assertEqual([tab.label for tab in context["COOP_TABS"]], ["Coopérative", "Mon plan", "Stock", "Prix", "Plus"])
        self.assertEqual([tab.label for tab in context["MORE_TABS"]], ["Conseils", "Alertes"])

    def test_plus_carries_the_number_of_alerts_and_lights_up_on_their_page(self):
        from alerts.services import alert_count
        from core.tests.test_pluggable import context_for

        count = alert_count(account("coop.esp"))
        plus = context_for(account("coop.esp"), "/ma-cooperative/alertes/")["COOP_TABS"][-1]

        self.assertTrue(count, "la démonstration a des alertes pour Espoir")
        self.assertEqual((plus.label, plus.badge, plus.active), ("Plus", count, True))

    def test_the_plus_page_lists_the_other_sections(self):
        self.client.force_login(account("coop.esp"))

        page = self.client.get("/ma-cooperative/plus/")

        self.assertContains(page, 'href="/ma-cooperative/conseils/"')
        self.assertContains(page, 'href="/ma-cooperative/alertes/"')
        self.assertContains(page, 'aria-current="page"')  # l'onglet « Plus » est allumé

    def test_only_plus_lights_up_on_its_page(self):
        from core.tests.test_pluggable import context_for

        context = context_for(account("coop.esp"), "/ma-cooperative/plus/")

        self.assertEqual([tab.label for tab in context["COOP_TABS"] if tab.active], ["Plus"])

    def test_the_plus_page_is_for_cooperative_accounts_only(self):
        self.client.force_login(account("agent.b"))

        self.assertRedirects(self.client.get("/ma-cooperative/plus/"), "/", fetch_redirect_response=False)


@override_settings(DEMO_MODE=True)
class CoopActionsTests(TestCase):
    """« Saisir » : les formulaires de la coopérative réunis en tête de son accueil, proposés par les modules."""

    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def actions_block(self, username):
        self.client.force_login(account(username))
        page = self.client.get("/ma-cooperative/").content.decode()
        return page.split('id="h-saisir"', 1)[1].split("</section>", 1)[0] if 'id="h-saisir"' in page else ""

    def test_the_administrator_finds_every_form_on_the_home(self):
        block = self.actions_block("coop.esp")

        hrefs = [href for href in ("/ma-cooperative/plan/", "/stocks/ESP/entree/ajouter/", "/stocks/ESP/sortie/ajouter/",
                                   "/ma-cooperative/documents/ajouter/") if f'href="{href}"' in block]
        self.assertEqual(len(hrefs), 4, block)
        self.assertLess(block.index("/ma-cooperative/plan/"), block.index("/stocks/ESP/entree/ajouter/"))

    def test_the_sheet_waits_while_an_update_awaits_the_pam(self):
        from registry.models import SheetUpdate

        self.assertTrue(SheetUpdate.objects.filter(cooperative__code="ESP", status=SheetUpdate.PENDING).exists())
        self.assertNotIn('href="/ma-cooperative/fiche/"', self.actions_block("coop.esp"))

        SheetUpdate.objects.filter(cooperative__code="ESP", status=SheetUpdate.PENDING).delete()
        self.assertIn('href="/ma-cooperative/fiche/"', self.actions_block("coop.esp"))

    def test_a_member_who_only_reads_gets_no_form(self):
        self.assertEqual(self.actions_block("membre.esp"), "")
