"""Tests du module « Convergence » : une ligne par coopérative, une colonne par module, la note de situation."""
from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from docx import Document

from convergence import services
from core.coverage import ACTIVE, MISSING, WATCH
from core.demo import run_demo_setup
from plans.models import Cooperative
from plans.services import dashboard_data

COLUMNS = ["Plan d'engagement", "Fiche de la coopérative", "Séances de nutrition", "Stock du magasin",
           "Prix des marchés"]


class ConvergenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup()

    def login(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    def test_each_module_brings_its_column_in_order(self):
        view = services.build(Cooperative.objects.all())
        self.assertEqual([column.label for column in view.columns], COLUMNS)
        self.assertEqual(view.total, 16)
        self.assertEqual([region.name for region in view.regions], ["Extrême-Nord", "Adamaoua", "Est"])
        for row in view.rows:
            self.assertEqual(len(row.cells), len(COLUMNS))
            self.assertTrue(all(cell.state in (ACTIVE, WATCH, MISSING) and cell.text for cell in row.cells))

    @override_settings(MODULES=("registre", "sbcc", "convergence"))
    def test_a_module_switched_off_takes_its_column_away(self):
        view = services.build(Cooperative.objects.all())
        self.assertEqual([column.label for column in view.columns],
                         ["Plan d'engagement", "Fiche de la coopérative", "Séances de nutrition"])

    def test_the_counts_agree_with_the_cells(self):
        view = services.build(Cooperative.objects.all())
        self.assertEqual(view.complete, sum(1 for row in view.rows if all(c.state == ACTIVE for c in row.cells)))
        self.assertEqual(sum(region.complete for region in view.regions), view.complete)
        for index, total in enumerate(view.totals):
            states = [row.cells[index].state for row in view.rows]
            self.assertEqual((total.active, total.watch, total.missing),
                             (states.count(ACTIVE), states.count(WATCH), states.count(MISSING)))
        self.assertTrue(all(not row.complete for row in view.priorities))

    def test_late_commitments_ask_for_follow_up(self):
        late = dashboard_data(Cooperative.objects.all()).late_rows[0].cooperative
        row = next(row for row in services.build(Cooperative.objects.all()).rows if row.cooperative == late)
        self.assertEqual(row.cells[0].state, WATCH)
        self.assertIn("en retard", row.cells[0].text)

    def test_the_page_shows_the_headline_regions_and_every_cooperative(self):
        self.login("suivi.maroua")
        page = self.client.get("/convergence/")
        view = services.build(Cooperative.objects.all())
        self.assertContains(page, "<h1>Convergence</h1>", html=True)
        self.assertContains(page, f"{view.complete}<span>&nbsp;sur {view.total}</span>")
        self.assertContains(page, view.headline_label.capitalize())
        for name in ("Extrême-Nord", "Adamaoua", "Est", "Où agir d'abord", "Note de situation"):
            self.assertContains(page, name)
        for row in view.rows:
            self.assertContains(page, row.cooperative.name)
        self.assertContains(page, 'class="chart"')

    def test_agencies_and_agents_read_it_cooperatives_do_not(self):
        for username, status in (("admin", 200), ("agence.fao", 200), ("admin.fao", 200), ("agent.b", 200),
                                 ("lecteur", 200), ("coop.esp", 403), ("membre.esp", 403)):
            with self.subTest(username=username):
                self.login(username)
                self.assertEqual(self.client.get("/convergence/").status_code, status)
                self.assertEqual(self.client.get("/convergence/note/").status_code, status)

    def test_the_situation_note_downloads_as_a_word_document(self):
        self.login("agence.fao")
        response = self.client.get("/convergence/note/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("wordprocessingml", response["Content-Type"])
        self.assertIn('attachment; filename="note-de-situation-2027-04-19.docx"', response["Content-Disposition"])
        document = Document(BytesIO(response.content))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        cells = "\n".join(cell.text for table in document.tables for row in table.rows for cell in row.cells)
        self.assertIn("Note de situation", text)
        self.assertIn("19 avril 2027", text)
        self.assertIn(services.build(Cooperative.objects.all()).headline, text)
        self.assertRegex(text, r"\d+ membres, dont \d+\u00a0% de femmes\.")
        for name in ("Extrême-Nord", "Adamaoua", "Est", "Espoir"):
            self.assertIn(name, cells)
        self.assertIn("Plan d'engagement", cells)

    @override_settings(MODULES=("registre",))
    def test_switched_off_its_pages_are_not_found(self):
        self.login("suivi.maroua")
        self.assertEqual(self.client.get("/convergence/").status_code, 404)
        self.assertEqual(self.client.get("/convergence/note/").status_code, 404)
