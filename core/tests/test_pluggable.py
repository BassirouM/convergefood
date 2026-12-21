"""Un module se branche en déclarant ce qu'il apporte ; le reste de la plateforme ne change pas."""
import io
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils.html import escape

from alerts.services import alert_count, compute_alerts
from core import checks, modules
from core import permissions as perms
from core.modules import Alert, AlertType, ModuleSpec, NavEntry
from core.navigation import cooperative_tabs, user_context
from core.overview import module_lines
from kobo.models import MockSubmission
from kobo.registry import KoboForm, all_forms, enabled_forms, get_form
from kobo.simulation import build_payload
from kobo.sync import run_sync
from kobo.tests.test_kobo import load_plans, make_user
from plans.models import Cooperative

FIVE_MODULES = ("registre", "alertes", "stocks", "prix", "sbcc")
SAMPLE = "core.tests.sample_module"
WITH_SAMPLE = {"INSTALLED_APPS": [*settings.INSTALLED_APPS, SAMPLE], "ROOT_URLCONF": "core.tests.sample_urlconf",
               "MODULES": (*FIVE_MODULES, "exemple"), "DEMO_MODE": True, "KOBO_MODE": "mock"}


def context_for(user, path: str = "/") -> dict:
    request = RequestFactory().get(path)
    request.user = user
    return user_context(request)


@override_settings(MODULES=FIVE_MODULES, DEMO_MODE=True, KOBO_MODE="mock")
class MenuTests(TestCase):
    """Le menu et les onglets sont maintenant composés par les modules : ils doivent rester ceux d'avant."""

    @classmethod
    def setUpTestData(cls):
        load_plans()
        cls.staff = make_user("suivi.menu", perms.SUIVI)
        cls.reader = make_user("lecteur.menu", perms.LECTEUR)
        cls.coop = make_user("coop.menu", perms.COOPERATIVE, cooperative=Cooperative.objects.get(code="ESP"))

    def test_the_main_menu_keeps_its_entries_in_the_same_order(self):
        labels = [item.label for item in context_for(self.staff)["NAV"]]

        # Mots simples : « Coopératives », « Nutrition », « Liaison Kobo » ; « Visites à valider » dans « Vérifier »
        self.assertEqual(labels, ["Accueil", "Tableau de bord", "Coopératives", "Alertes", "Stocks", "Prix", "Nutrition",
                                  "Contenus", "Visites à valider", "Mises à jour", "Déclarations", "Formulaire Kobo",
                                  "Liaison Kobo"])

    def test_a_reader_does_not_see_what_asks_for_a_right(self):
        labels = [item.label for item in context_for(self.reader)["NAV"]]

        self.assertEqual(labels, ["Accueil", "Tableau de bord", "Coopératives", "Alertes", "Stocks", "Prix", "Nutrition"])

    def test_a_cooperative_keeps_its_tabs_in_the_same_order(self):
        context = context_for(self.coop)

        # Cinq onglets au plus en bas du téléphone : les suivants passent sous « Plus »
        self.assertEqual([tab.label for tab in context["COOP_TABS"]], ["Coopérative", "Mon plan", "Stock", "Prix", "Plus"])
        self.assertEqual([tab.label for tab in context["MORE_TABS"]], ["Conseils", "Alertes"])
        self.assertEqual([item.label for item in context["NAV"]],
                         ["Coopérative", "Tableau de bord", "Mon plan", "Stock", "Prix", "Conseils", "Alertes"])
        self.assertEqual([item.label for item in context["MENU_NAV"]], ["Tableau de bord"])

    def record_tabs(self, user, current="stock"):
        return cooperative_tabs(Cooperative.objects.get(code="ESP"), current, user)

    def test_the_record_of_a_cooperative_keeps_its_tabs(self):
        tabs = self.record_tabs(self.staff)

        self.assertEqual([(tab["key"], tab["label"], tab["url"]) for tab in tabs], [
            ("engagements", "Engagements", "/plans/ESP/"), ("visites", "Visites", "/plans/ESP/visites/"),
            ("stock", "Stock", "/stocks/ESP/"), ("sbcc", "Nutrition", "/sbcc/ESP/"),
            ("fiche", "Fiche et documents", "/cooperatives/ESP/"),
            ("profil", "Profil et diagnostic", "/cooperatives/ESP/profil/")])
        self.assertEqual([tab["key"] for tab in tabs if tab["on"]], ["stock"])

    def test_the_documents_tab_is_only_for_those_who_may_open_the_record(self):
        # Les agences et le MINADER lisent le profil et le diagnostic, pas les documents ; la coopérative a sa propre page.
        expected = {self.reader: ["engagements", "visites", "stock", "sbcc", "profil"],
                    self.coop: ["engagements", "visites", "stock", "sbcc"]}
        for user, keys in expected.items():
            with self.subTest(user=user.username):
                self.assertEqual([tab["key"] for tab in self.record_tabs(user)], keys)

    def test_a_module_switched_off_takes_its_record_tab_away(self):
        with self.settings(MODULES=("alertes", "prix")):
            self.assertEqual([tab["key"] for tab in self.record_tabs(self.staff)], ["engagements", "visites"])

    def test_the_page_open_is_marked_in_the_menu(self):
        active = [item.key for item in context_for(self.staff, "/stocks/")["NAV"] if item.active]

        self.assertEqual(active, ["stock"])

    def test_an_entry_shows_the_number_its_module_counts(self):
        expected = alert_count(self.staff)
        staff = {item.key: item.badge for item in context_for(self.staff)["NAV"]}
        coop_context = context_for(self.coop)
        coop = {tab.key: tab.badge for tab in coop_context["COOP_TABS"] + coop_context["MORE_TABS"]}

        self.assertGreater(expected, 0)
        self.assertEqual(staff["alerts"], expected)
        self.assertEqual(staff["plans"], 0)
        self.assertEqual(coop["coop_alerts"], alert_count(self.coop))
        self.assertGreater(coop["coop_alerts"], 0)
        self.assertEqual(coop["more"], coop["coop_alerts"])  # le nombre se voit sur « Plus »

    def test_the_formulaire_kobo_entry_leaves_with_the_real_kobo(self):
        with self.settings(KOBO_MODE="live"):
            labels = [item.label for item in context_for(self.staff)["NAV"]]

        self.assertNotIn("Formulaire Kobo", labels)
        self.assertIn("Liaison Kobo", labels)

    def test_a_module_switched_off_leaves_the_menu_and_the_tabs(self):
        with self.settings(MODULES=("registre", "alertes", "prix")):
            labels = [item.label for item in context_for(self.staff)["NAV"]]
            tabs = [tab.label for tab in context_for(self.coop)["COOP_TABS"]]

        self.assertEqual(labels, ["Accueil", "Tableau de bord", "Coopératives", "Alertes", "Prix", "Visites à valider",
                                  "Mises à jour", "Déclarations", "Formulaire Kobo", "Liaison Kobo"])
        self.assertEqual(tabs, ["Coopérative", "Mon plan", "Prix", "Alertes"])


class DiscoveryTests(SimpleTestCase):
    def test_each_application_declares_its_module_in_its_own_file(self):
        self.assertEqual([module.key for module in modules.listed_modules()],
                         ["plans", "convergence", "alertes", "stocks", "prix", "sbcc", "registre", "ressources"])
        self.assertEqual([module.key for module in modules.planned_modules()],
                         ["ventes", "intrants", "formations", "finances", "recoltes", "carte"])

    def test_a_planned_module_leaves_the_roadmap_the_day_it_is_installed(self):
        roadmap = (ModuleSpec("stocks", "Stocks", "Déjà installé.", "stock", status=modules.PLANNED),
                   ModuleSpec("carte", "Carte", "Pas encore.", "lieu", status=modules.PLANNED))

        with mock.patch("core.roadmap.PLANNED_MODULES", roadmap):
            self.assertEqual([module.key for module in modules.planned_modules()], ["carte"])
            self.assertTrue(modules.get_module("stocks").enabled)

    def test_the_alert_types_come_from_the_modules_in_their_order(self):
        self.assertEqual([(kind.key, kind.label, kind.icon) for kind in modules.alert_types().values()], [
            ("engagement_en_retard", "Engagement en retard", "attention"),
            ("echeance_proche", "Échéance dans les 14 jours", "horloge"),
            ("sans_visite", "Coopérative sans visite", "visites"),
            ("stock_bas", "Stock bas", "stock"),
            ("variation_prix", "Forte variation de prix", "prix")])

    def test_an_alert_of_an_unknown_type_keeps_a_neutral_icon(self):
        self.assertEqual(Alert("inconnu", "information", "Titre").icon, "attention")

    def test_a_module_switched_off_takes_its_alert_types_away(self):
        with self.settings(MODULES=("alertes",)):
            self.assertEqual(list(modules.alert_types()), ["engagement_en_retard", "echeance_proche", "sans_visite"])

    def test_each_protected_folder_has_the_rule_of_its_module(self):
        self.assertEqual({folder: path for module in modules.installed_modules() for folder, path in module.media.items()},
                         {"preuves": "plans.media.photo_visible", "declarations": "plans.media.declaration_photo_visible",
                          "documents": "registry.media.document_visible", "sbcc": "sbcc.media.content_visible",
                          "ressources": "resources.media.resource_visible"})

    def test_the_kobo_forms_come_from_the_modules(self):
        self.assertEqual([form.key for form in all_forms()], ["suivi", "stock", "prix", "sbcc"])
        self.assertEqual(modules.get_module("stocks").kobo_forms, ("stock",))

    def test_the_word_tous_turns_every_installed_module_on(self):
        with self.settings(MODULES=(modules.ALL,)):
            self.assertTrue(all(module.enabled for module in modules.installed_modules()))
            self.assertTrue(perms.module_enabled("stocks"))
        with self.settings(MODULES=("prix",)):
            self.assertFalse(perms.module_enabled("stocks"))


@override_settings(**WITH_SAMPLE)
class PluggedModuleTests(TestCase):
    """Un module ajouté à INSTALLED_APPS, et rien d'autre : la plateforme le montre partout où il a sa place."""

    @classmethod
    def setUpTestData(cls):
        load_plans()
        cls.staff = make_user("suivi.essai", perms.SUIVI)
        cls.coop = make_user("coop.essai", perms.COOPERATIVE, cooperative=Cooperative.objects.get(code="ESP"))

    def setUp(self):
        from core.tests.sample_module import kobo as sample

        sample.RECEIVED.clear()
        self.sample = sample

    def test_its_page_answers_and_its_entry_is_in_the_menu(self):
        self.client.force_login(self.staff)

        page = self.client.get("/exemple/")
        entries = {item.label: item.url for item in context_for(self.staff)["NAV"]}

        self.assertContains(page, "Page du module d'essai")
        self.assertEqual(entries["Essai"], "/exemple/")
        self.assertEqual(list(entries)[-1], "Essai")  # son rang le place après les entrées de la plateforme

    def test_its_tab_is_in_the_space_of_a_cooperative(self):
        context = context_for(self.coop)
        tabs = {tab.label: tab.url for tab in context["COOP_TABS"] + context["MORE_TABS"]}

        self.assertEqual(tabs["Essai"], "/exemple/")

    def test_its_tab_is_on_the_record_of_a_cooperative(self):
        tabs = cooperative_tabs(Cooperative.objects.get(code="ESP"), "exemple", self.staff)

        self.assertEqual([tab["label"] for tab in tabs],
                         ["Engagements", "Essai", "Visites", "Stock", "Nutrition", "Fiche et documents",
                          "Profil et diagnostic"])  # son rang le place
        self.assertEqual((tabs[1]["url"], tabs[1]["on"]), ("/exemple/ESP/", True))

    def test_its_kobo_form_is_synchronised_by_its_own_handler(self):
        form = get_form("exemple")
        payload = build_payload(form, "agent.a", {"cooperative": "ESP", "valeur": "12"}, form.id_base + 1)
        MockSubmission.objects.create(kobo_id=payload["_id"], asset_uid=form.mock_uid, payload=payload)

        run = run_sync(form="exemple")

        self.assertIn(form, enabled_forms())
        self.assertEqual((run.received, run.created, run.error_count), (1, 1, 0))
        self.assertEqual([row["valeur"] for row in self.sample.RECEIVED], ["12"])

    def test_its_form_is_written_with_the_others(self):
        with tempfile.TemporaryDirectory() as folder:
            call_command("export_xlsform", dossier=folder, stdout=io.StringIO())
            written = sorted(path.name for path in Path(folder).iterdir())

        self.assertIn("releve_essai.xlsx", written)
        self.assertEqual(len(written), 5)

    def test_its_alerts_and_its_figures_join_those_of_the_platform(self):
        alerts = [alert.title for alert in compute_alerts(self.staff)]
        lines = {line.module.key: line.summary for line in module_lines(self.staff)}

        self.assertIn("Alerte du module d'essai", alerts)
        self.assertEqual(lines["exemple"].figures[0].label, "relevés d'essai")

    def test_its_alert_type_has_its_label_and_its_icon(self):
        self.client.force_login(self.staff)

        page = self.client.get("/alertes/")
        alert = Alert("exemple", "information", "Titre")

        self.assertContains(page, '<option value="exemple"')
        self.assertContains(page, escape("Alerte d'essai"))
        self.assertEqual(alert.icon, "prix")

    def test_its_files_follow_its_own_access_rule(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            (Path(folder) / "exemple").mkdir()
            for name in ("visible.txt", "cache.txt"):
                (Path(folder) / "exemple" / name).write_text("essai", encoding="utf-8")
            self.client.force_login(self.staff)
            with self.settings(MEDIA_ROOT=folder):
                shown = self.client.get("/media/exemple/visible.txt")
                hidden = self.client.get("/media/exemple/cache.txt")
                with self.settings(MODULES=FIVE_MODULES):
                    switched_off = self.client.get("/media/exemple/visible.txt")
            shown_content = b"".join(shown.streaming_content) if shown.status_code == 200 else b""

        self.assertEqual((shown.status_code, shown_content), (200, b"essai"))
        self.assertEqual((hidden.status_code, switched_off.status_code), (404, 404))

    def test_it_is_listed_with_the_modules_of_the_platform(self):
        self.client.force_login(self.staff)

        page = self.client.get("/modules/")

        self.assertContains(page, escape("Module d'essai"))
        self.assertContains(page, escape("Relevé d'essai"))
        self.assertNotContains(page, "Socle de la plateforme")  # les pièces du socle ne sont pas des modules à présenter

    def test_switched_off_it_disappears_everywhere(self):
        with self.settings(MODULES=FIVE_MODULES):
            labels = [item.label for item in context_for(self.staff)["NAV"]]
            alerts = [alert.title for alert in compute_alerts(self.staff)]

            self.assertNotIn("Essai", labels)
            self.assertNotIn("Alerte du module d'essai", alerts)
            self.assertNotIn(get_form("exemple"), enabled_forms())


class WithoutTheSampleTests(SimpleTestCase):
    def test_the_sample_module_is_not_part_of_the_platform(self):
        self.assertIsNone(modules.get_module("exemple"))


def spec(key="a", **more) -> ModuleSpec:
    return ModuleSpec(key, "Module", "Résumé.", "plans", **more)


def form(key="f", switch=None, **changed) -> KoboForm:
    values = {"id_string": f"formulaire_{key}", "default_mock_uid": f"aDemo{key}", "mock_setting": f"KOBO_MOCK_{key}",
              "live_setting": f"KOBO_{key}", "id_base": 47_000_000 + sum(map(ord, key))} | changed
    return KoboForm(key, "Formulaire", values["id_string"], switch, values["default_mock_uid"], values["mock_setting"],
                    values["live_setting"], "kobo.sync.apply_followup", values["id_base"])


class DeclarationTests(SimpleTestCase):
    """Deux modules qui se marchent dessus arrêtent le démarrage avec une phrase claire."""

    def test_the_platform_as_delivered_has_nothing_to_fix(self):
        self.assertEqual(modules.problems(modules.installed_modules()), [])

    def test_two_modules_cannot_share_a_key(self):
        self.assertEqual(modules.problems([spec("a"), spec("a"), spec("b")]), ["Deux modules portent la clé « a »."])

    def test_an_unknown_extension_point_is_named_with_the_possible_ones(self):
        found = modules.problems([spec(hooks={"alert": "x.y", "alerts": "x.z"})])

        self.assertEqual(len(found), 1)
        self.assertIn("« alert »", found[0])
        self.assertIn("alerts, home_summary", found[0])

    def test_two_menu_entries_cannot_share_a_key(self):
        entry = NavEntry("meme", "Entrée", "plans", "core:home")

        found = modules.problems([spec("a", nav=(entry,)), spec("b", nav=(entry,))])

        self.assertEqual(found, ["Deux entrées de menu portent la clé « meme »."])

    def test_two_tabs_cannot_share_a_key_but_a_tab_may_reuse_the_key_of_a_menu_entry(self):
        entry = NavEntry("meme", "Entrée", "plans", "core:home")

        self.assertEqual(modules.problems([spec("a", coop_tabs=(entry,)), spec("b", coop_tabs=(entry,))]),
                         ["Deux onglets portent la clé « meme »."])
        self.assertEqual(modules.problems([spec("a", nav=(entry,), coop_tabs=(entry,), record_tabs=(entry,))]), [])

    def test_two_tabs_of_the_record_of_a_cooperative_cannot_share_a_key(self):
        entry = NavEntry("meme", "Entrée", "plans", "core:home")

        self.assertEqual(modules.problems([spec("a", record_tabs=(entry,)), spec("b", record_tabs=(entry,))]),
                         ["Deux onglets de fiche portent la clé « meme »."])

    def test_two_modules_cannot_share_an_alert_type(self):
        kind = AlertType("meme", "Alerte")

        self.assertEqual(modules.problems([spec("a", alert_types=(kind,)), spec("b", alert_types=(kind,))]),
                         ["Deux types d'alerte portent la clé « meme »."])

    def test_two_modules_cannot_guard_the_same_folder(self):
        found = modules.problems([spec("a", media={"photos": "a.media.rule"}), spec("b", media={"photos": "b.media.rule"})])

        self.assertEqual(found, ["Deux modules gardent le dossier de fichiers « photos »."])

    def test_two_kobo_forms_cannot_share_an_identity(self):
        for attribute, value in (("id_string", "meme_formulaire"), ("id_base", 47_500_000), ("default_mock_uid", "aMeme"),
                                 ("mock_setting", "KOBO_MOCK_MEME"), ("live_setting", "KOBO_MEME")):
            with self.subTest(attribute=attribute):
                found = modules.problems([spec("a", forms=(form("f", **{attribute: value}),)),
                                          spec("b", forms=(form("g", **{attribute: value}),))])

                self.assertEqual(found, [f"Deux formulaires Kobo ont la même valeur de `{attribute}` : « {value} »."])

    def test_two_kobo_forms_cannot_share_a_key(self):
        found = modules.problems([spec("a", forms=(form("f"), form("f", id_string="autre", default_mock_uid="aAutre",
                                                                  mock_setting="M", live_setting="L", id_base=1)))])

        self.assertEqual(found, ["Deux formulaires Kobo ont la même valeur de `key` : « f »."])

    def test_a_form_follows_the_switch_of_its_module(self):
        found = modules.problems([spec("a", setting="formations", forms=(form("f", switch="stocks"),))])

        self.assertEqual(len(found), 1)
        self.assertIn("« f »", found[0])
        self.assertIn("« stocks »", found[0])
        self.assertIn("« formations »", found[0])

    def test_a_module_that_takes_a_key_already_used_stops_the_start(self):
        with self.settings(INSTALLED_APPS=[*settings.INSTALLED_APPS, "core.tests.clashing_module"]):
            with self.assertRaisesMessage(ImproperlyConfigured, "Deux modules portent la clé « stocks »."):
                modules.installed_modules()


class WiringCheckTests(SimpleTestCase):
    """`python manage.py check` nomme chaque chemin d'un module qui ne mène à aucune fonction."""

    def test_the_platform_as_delivered_passes_the_check(self):
        self.assertEqual(checks.module_wiring(None), [])
        self.assertEqual(checks.module_names(None), [])

    def test_each_path_that_leads_nowhere_is_named(self):
        with self.settings(INSTALLED_APPS=[*settings.INSTALLED_APPS, "core.tests.broken_module"]):
            found = checks.module_wiring(None)

        self.assertEqual({error.id for error in found}, {"core.E001"})
        messages = sorted(error.msg for error in found)
        self.assertEqual(len(messages), 8, messages)
        for part in ("core.tests.broken_module.module.nobody »", "core.tests.broken_module.module.nobody_either",
                     "core.tests.broken_module.module.no_rule",
                     "core.tests.broken_module.nowhere.count",
                     "core.tests.broken_module.kobo.apply", "core.tests.broken_module.module.clear",
                     "core.tests.broken_module.kobo.xlsform", "core.tests.broken_module.module.no_alerts"):
            self.assertEqual(sum(part in message for message in messages), 1, part)
        self.assertTrue(all("« casse »" in message for message in messages))

    def test_a_name_in_the_modules_setting_that_matches_no_module_is_reported(self):
        with self.settings(MODULES=("registre", "stoks")):
            found = checks.module_names(None)

        self.assertEqual([warning.id for warning in found], ["core.W001"])
        self.assertIn("« stoks »", found[0].msg)
        self.assertIn("alertes, convergence, prix, registre, ressources, sbcc, stocks", found[0].hint)

    def test_the_word_tous_is_not_a_module_name_to_report(self):
        with self.settings(MODULES=(modules.ALL,)):
            self.assertEqual(checks.module_names(None), [])


class BrokenMenuTests(TestCase):
    def test_a_menu_entry_whose_function_is_missing_fails_loudly(self):
        user = make_user("suivi.casse", perms.SUIVI)

        with self.settings(INSTALLED_APPS=[*settings.INSTALLED_APPS, "core.tests.broken_module"],
                           MODULES=(modules.ALL,)):
            with self.assertRaisesMessage(ImproperlyConfigured, "« casse »"):
                context_for(user)
