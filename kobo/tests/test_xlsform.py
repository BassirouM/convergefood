"""Les formulaires Kobo au format XLSForm. Ce que Kobo ou MoDa reçoit, la plateforme sait le lire."""
import io
import re
import tempfile
import unittest
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings
from openpyxl import load_workbook

from kobo import xlsform
from kobo.registry import all_forms, get_form
from kobo.simulation import build_payload
from kobo.sync import CREATED
from kobo.tests.test_kobo import load_plans
from plans.constants import STATES
from plans.models import Commitment, Cooperative, Market
from prices.models import PriceProduct
from sbcc.models import FACILITATORS, THEMES, SbccMessage
from sbcc.models import KINDS as SESSION_KINDS
from stock.models import IN, IN_REASONS, OUT, OUT_REASONS, StockItem

try:  # le convertisseur officiel d'XLSForm, celui de Kobo et d'Ona ; installé avec requirements-dev.txt
    from pyxform.xls2xform import convert
except ImportError:
    convert = None

NAME = re.compile(r"^[a-z][a-z0-9_]*$")  # un nom de question que Kobo accepte tel quel
DAY = "2027-04-12"


def load_references() -> None:
    load_plans()
    load_catalogue()


def load_catalogue() -> None:
    """Articles, produits et messages : ce que les formulaires proposent en plus des coopératives et des engagements."""
    StockItem.objects.create(code="riz_paddy", label="Riz paddy", unit="kg", position=1)
    StockItem.objects.create(code="lait", label="Lait frais", unit="litres", position=2)
    PriceProduct.objects.create(code="riz_paddy", label="Riz paddy", unit="FCFA/kg", position=1)
    PriceProduct.objects.create(code="oeufs", label="Œufs (plateau de 30)", unit="FCFA/plateau", position=2)
    SbccMessage.objects.create(code="NUT-01", theme="nutrition", title="Manger varié chaque jour", text="…", position=1)
    SbccMessage.objects.create(code="HYG-01", theme="hygiene", title="Se laver les mains", text="…", position=2)


@override_settings(DEMO_MODE=True, KOBO_MODE="mock")
class XlsFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        load_references()

    def names(self, key: str, list_name: str) -> list[str]:
        return [choice.name for choice in xlsform.definition(get_form(key)).choices if choice.list_name == list_name]

    def question(self, key: str, name: str):
        return next(question for question in xlsform.definition(get_form(key)).questions if question.name == name)

    def test_every_question_the_platform_reads_is_in_the_form_and_outside_any_group(self):
        for form in all_forms():
            definition = xlsform.definition(form)
            names = [question.name for question in definition.questions]
            with self.subTest(form=form.key):
                self.assertLessEqual(set(form.fields), set(names))
                self.assertEqual(len(names), len(set(names)))
                self.assertEqual([name for name in names if not NAME.match(name)], [])
                self.assertEqual([q.type for q in definition.questions if q.type.startswith(("begin", "end"))], [])

    def test_each_list_a_question_uses_has_answers_and_no_answer_is_orphan(self):
        for form in all_forms():
            definition = xlsform.definition(form)
            used = {q.type.partition(" ")[2] for q in definition.questions if q.type.startswith("select_")}
            filled = {choice.list_name for choice in definition.choices}
            with self.subTest(form=form.key):
                self.assertEqual(used, filled)
                self.assertEqual([choice.name for choice in definition.choices if " " in choice.name], [])
                pairs = [(choice.list_name, choice.name) for choice in definition.choices]
                self.assertEqual(len(pairs), len(set(pairs)))  # Kobo refuse deux fois le même code dans une liste

    def test_the_answers_offered_are_the_ones_the_platform_knows(self):
        self.assertEqual(self.names("suivi", "etats"), list(STATES))
        self.assertEqual(self.names("suivi", "cooperatives"), list(Cooperative.objects.values_list("code", flat=True)))
        self.assertEqual(self.names("stock", "types_mouvement"), [IN, OUT])
        self.assertEqual(self.names("stock", "articles"), ["riz_paddy", "lait"])
        self.assertEqual(self.names("prix", "marches"), list(Market.objects.values_list("code", flat=True)))
        self.assertEqual(self.names("sbcc", "themes"), list(THEMES))
        self.assertEqual(self.names("sbcc", "types_seance"), list(SESSION_KINDS))
        self.assertEqual(self.names("sbcc", "animateurs"), list(FACILITATORS))
        self.assertEqual(self.names("sbcc", "messages"), ["NUT-01", "HYG-01"])

    def test_the_commitments_offered_are_those_of_the_chosen_cooperative(self):
        definition = xlsform.definition(get_form("suivi"))
        commitments = [choice for choice in definition.choices if choice.list_name == "engagements"]
        espoir = [choice for choice in commitments if dict(choice.filters)["coop"] == "ESP"]

        self.assertEqual(self.question("suivi", "engagement").choice_filter, "coop=${cooperative}")
        self.assertEqual(len(commitments), Commitment.objects.count())
        self.assertEqual({choice.name[:3] for choice in espoir}, {"ESP"})
        self.assertEqual(len(espoir), Commitment.objects.filter(plan__cooperative__code="ESP").count())

    def test_a_commitment_is_shown_with_its_code_its_text_and_its_target(self):
        commitment = Commitment.objects.filter(target__isnull=False).order_by("code").first()
        definition = xlsform.definition(get_form("suivi"))
        label = next(choice.label for choice in definition.choices if choice.name == commitment.code)

        self.assertTrue(label.startswith(f"{commitment.code} : {commitment.text} (cible : "), label)

    def test_the_reasons_offered_follow_the_kind_of_movement(self):
        definition = xlsform.definition(get_form("stock"))
        motif = self.question("stock", "motif")

        entries = [choice.label for choice in xlsform.offered(definition, motif, {"type_mouvement": IN})]
        exits = [choice.label for choice in xlsform.offered(definition, motif, {"type_mouvement": OUT})]

        self.assertEqual(sorted(entries), sorted(IN_REASONS))
        self.assertEqual(sorted(exits), sorted(OUT_REASONS))

    def test_a_price_is_asked_for_each_product_as_a_whole_number(self):
        riz, oeufs = self.question("prix", "prix_riz_paddy"), self.question("prix", "prix_oeufs")

        self.assertEqual((riz.type, riz.required, oeufs.type), ("integer", False, "integer"))
        self.assertIn("FCFA/kg", riz.hint)

    def test_a_date_cannot_be_in_the_future_and_a_photo_is_reduced_on_the_phone(self):
        for key, name in (("suivi", "date_visite"), ("stock", "date_mouvement"), ("prix", "semaine"), ("sbcc", "date_seance")):
            with self.subTest(question=name):
                self.assertEqual((self.question(key, name).type, self.question(key, name).constraint), ("date", ". <= today()"))
        photo = self.question("suivi", "photo")
        self.assertEqual((photo.type, photo.required, photo.parameters), ("image", False, "max-pixels=1280"))

    def test_a_form_filled_on_a_phone_is_read_by_the_platform(self):
        """La preuve que le formulaire et la plateforme vont ensemble : une soumission remplie d'après le fichier est acceptée."""
        for form in all_forms():
            definition = xlsform.definition(form)
            payload = build_payload(form, "agent.a", xlsform.sample_answers(definition, DAY), form.id_base + 1)
            with self.subTest(form=form.key):
                self.assertEqual(form.apply(payload), CREATED)

    def test_a_sample_submission_gives_one_answer_per_question_except_the_photo(self):
        definition = xlsform.definition(get_form("suivi"))

        answers = xlsform.sample_answers(definition, DAY, note="Essai de liaison")

        self.assertEqual(set(answers), {question.name for question in definition.questions} - {"photo"})
        self.assertEqual((answers["date_visite"], answers["commentaire"]), (DAY, "Essai de liaison"))
        self.assertTrue(answers["engagement"].startswith(answers["cooperative"]))  # un engagement de la coopérative choisie

    def test_a_filter_written_another_way_is_refused_rather_than_ignored(self):
        definition = xlsform.definition(get_form("suivi"))
        odd = xlsform.Question("select_one engagements", "engagement", "Engagement", choice_filter="contains(coop, 'E')")

        with self.assertRaisesMessage(ValueError, "Filtre de choix non reconnu"):
            xlsform.offered(definition, odd, {})

    def test_the_file_has_the_three_sheets_kobo_expects(self):
        content = xlsform.workbook_bytes(xlsform.definition(get_form("stock")), version="2027041901")
        book = load_workbook(io.BytesIO(content))
        survey = [[cell.value for cell in row] for row in book["survey"].iter_rows()]
        choices = [[cell.value for cell in row] for row in book["choices"].iter_rows()]
        settings_rows = [[cell.value for cell in row] for row in book["settings"].iter_rows()]

        self.assertEqual(book.sheetnames, ["survey", "choices", "settings"])
        self.assertEqual(survey[0][:5], ["type", "name", "label", "hint", "required"])
        self.assertIn("choice_filter", survey[0])
        motif = dict(zip(survey[0], next(row for row in survey if row[1] == "motif")))
        self.assertEqual((motif["type"], motif["required"]), ("select_one motifs", "yes"))
        self.assertEqual(choices[0], ["list_name", "name", "label", "pour"])
        self.assertEqual(dict(zip(*settings_rows)), {"form_title": "Mouvement de stock (site de test)",
                                                     "form_id": "mouvement_stock", "version": "2027041901"})

    def test_the_phone_also_records_when_and_by_whom_the_form_was_filled(self):
        """Les quatre champs automatiques que la plateforme envoie aussi quand la saisie est faite chez elle."""
        content = xlsform.workbook_bytes(xlsform.definition(get_form("sbcc")))
        rows = [[cell.value for cell in row][:2] for row in load_workbook(io.BytesIO(content))["survey"].iter_rows()]

        self.assertEqual(rows[1:5], [["start", "start"], ["end", "end"], ["today", "today"], ["username", "username"]])
        self.assertEqual(rows[5][1], "cooperative")

    @unittest.skipIf(convert is None, "pyxform n'est pas installé (requirements-dev.txt)")
    def test_the_official_converter_accepts_each_form_without_a_warning(self):
        for form in all_forms():
            definition, warnings = xlsform.definition(form), []
            result = convert(xlsform=xlsform.workbook_bytes(definition), warnings=warnings, file_type=".xlsx", form_name="data")
            with self.subTest(form=form.key):
                self.assertEqual(warnings, [])
                for question in definition.questions:  # chaque question à la racine : aucune dans un groupe
                    self.assertIn(f'nodeset="/data/{question.name}"', result.xform)

    @unittest.skipIf(convert is None, "pyxform n'est pas installé (requirements-dev.txt)")
    def test_the_lists_that_depend_on_an_answer_are_filtered_on_the_phone(self):
        suivi = convert(xlsform=xlsform.workbook_bytes(xlsform.definition(get_form("suivi"))), file_type=".xlsx", form_name="data")
        stock = convert(xlsform=xlsform.workbook_bytes(xlsform.definition(get_form("stock"))), file_type=".xlsx", form_name="data")

        self.assertIn("instance('engagements')/root/item[coop=/data/cooperative]", re.sub(r"\s+", "", suivi.xform))
        self.assertIn("instance('motifs')/root/item[pour=/data/type_mouvementorpour='tous']", re.sub(r"\s+", "", stock.xform))
        self.assertIn('orx:max-pixels="1280"', suivi.xform)

    def test_the_command_writes_one_file_per_form(self):
        with tempfile.TemporaryDirectory() as folder:
            out = io.StringIO()
            call_command("export_xlsform", dossier=folder, stdout=out)
            written = sorted(path.name for path in Path(folder).iterdir())
            sheets = load_workbook(Path(folder) / "suivi_engagement.xlsx").sheetnames

        self.assertEqual(written, ["mouvement_stock.xlsx", "releve_prix.xlsx", "seance_sbcc.xlsx", "suivi_engagement.xlsx"])
        self.assertEqual(sheets, ["survey", "choices", "settings"])
        self.assertIn("4 formulaires", out.getvalue())
