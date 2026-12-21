"""Le menu des équipes est regroupé (Suivre, Activités, Vérifier, Kobo) : un trait sépare les groupes sur
ordinateur, un titre les annonce dans le menu du téléphone. Un module range ses entrées dans un groupe."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from core.demo import run_demo_setup
from core.tests.test_pluggable import context_for

ALL_MODULES = ("tous",)


def account(username):
    return get_user_model().objects.get(username=username)


def titles(username):
    return [(item.label, item.group_label) for item in context_for(account(username))["NAV"] if item.group_label]


@override_settings(DEMO_MODE=True, KOBO_MODE="mock", MODULES=ALL_MODULES)
class MenuGroupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_each_group_is_titled_on_its_first_entry(self):
        self.assertEqual(titles("admin"), [("Accueil", "Suivre"), ("Stocks", "Activités"),
                                           ("Visites à valider", "Vérifier"), ("Formulaire Kobo", "Kobo")])

    def test_the_menu_speaks_plain_words(self):
        labels = [item.label for item in context_for(account("suivi.maroua"))["NAV"]]

        self.assertEqual(labels, ["Accueil", "Tableau de bord", "Convergence", "Coopératives", "Alertes",
                                  "Ressources du projet", "Stocks", "Prix",
                                  "Nutrition", "Contenus", "Visites à valider", "Mises à jour", "Déclarations",
                                  "Formulaire Kobo", "Liaison Kobo"])

    def test_visits_to_validate_show_their_number(self):
        from kobo.views import TO_VALIDATE
        from plans.models import FollowUp

        waiting = FollowUp.objects.filter(validation_status__in=TO_VALIDATE).count()
        entry = next(item for item in context_for(account("suivi.maroua"))["NAV"] if item.key == "validation")

        self.assertTrue(waiting, "la démonstration a des visites à valider")
        self.assertEqual((entry.url, entry.badge), ("/kobo/validation/", waiting))

    def test_an_agent_does_not_validate_visits(self):
        labels = [item.label for item in context_for(account("agent.b"))["NAV"]]

        self.assertNotIn("Visites à valider", labels)

    def test_an_agent_reads_without_the_kobo_entry_tools(self):
        groups = [title for _label, title in titles("agent.b")]

        self.assertEqual(groups, ["Suivre", "Activités", "Vérifier"])

    def test_the_computer_menu_draws_a_line_between_groups(self):
        self.client.force_login(account("admin"))

        page = self.client.get("/").content.decode()
        bar = page.split('class="mainnav"', 1)[1].split("</nav>", 1)[0]

        self.assertEqual(bar.count('class="nav-sep"'), 3)

    def test_the_phone_menu_titles_each_group(self):
        self.client.force_login(account("admin"))

        menu = self.client.get("/").content.decode().split('class="phone-menu"', 1)[1].split("</nav>", 1)[0]

        for title in ("Suivre", "Activités", "Vérifier", "Kobo"):
            self.assertIn(f'<div class="menu-group">{title}</div>', menu)

    def test_an_entry_whose_module_names_no_group_is_titled_other(self):
        from core.modules import NavEntry
        from core.navigation import _items

        entries = [NavEntry("home", "Accueil", "accueil", "core:home", order=10, group="suivi"),
                   NavEntry("essai", "Essai", "plans", "plans:list", order=900)]

        items = _items(entries, account("admin"), "/")

        self.assertEqual([(item.label, item.group_label) for item in items],
                         [("Accueil", "Suivre"), ("Essai", "Autres rubriques")])
