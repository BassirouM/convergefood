"""Import des fiches du diagnostic (fichier Word) : chaque fiche devient le profil d'une coopérative.

Les parties 1 et 2 (identification, profil institutionnel) remplissent la fiche que la coopérative tient ensuite à
jour ; la partie 3 devient la situation de référence de son profil de maturité ; les parties 4 à 6 (contraintes,
éléments complémentaires, besoins et programmation proposée) s'affichent telles quelles.
"""
import io
from datetime import date
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from core import dates
from core import permissions as perms
from kobo.tests.test_kobo import make_user
from plans.models import Cooperative
from plans.tests import factories
from registry import fiches
from registry.models import MaturityAssessment
from registry.tests.fiches_word import FIRST, SECOND, fiches_docx


def reading_of(*sheets, **options):
    return fiches.read(io.BytesIO(fiches_docx(*sheets, **options)))


class ReadingTests(SimpleTestCase):
    def test_every_sheet_of_the_document_is_read_with_the_date_of_the_diagnostic(self):
        reading = reading_of(FIRST, SECOND)

        self.assertEqual([sheet.number for sheet in reading.sheets], [1, 2])
        self.assertEqual(reading.problems, [])
        self.assertEqual(reading.assessed_on, date(2026, 9, 1))
        self.assertEqual(reading.source, "Analyse diagnostique ConvergeFood, septembre 2026")

    def test_the_identification_is_written_as_in_cameroon(self):
        first, second = reading_of(FIRST, SECOND).sheets

        self.assertEqual((first.name, first.region, first.department, first.commune, first.locality),
                         ("KOULA SOLEIL", "Adamaoua", "Vina", "Ngaoundere 3e", "KOULA-CENTRE (quartier des Puits)"))
        self.assertEqual((second.name, second.region, second.department, second.commune),
                         ("GIC LES ÉLEVEURS DE TCHÉRÉ", "Extrême-Nord", "Mayo-Danay", "Kar hay"))
        self.assertEqual((first.sector, second.sector), ("lait", "oeufs"))
        self.assertEqual((first.organization_type, second.organization_type), ("cooperative", "gic"))

    def test_members_and_basic_capacities(self):
        first, second = reading_of(FIRST, SECOND).sheets

        self.assertEqual((first.members, first.women_pct, first.youth_pct), (12, 25, 50))
        self.assertEqual((first.bank_account, first.production_plan, first.basic_processing), (True, "document", True))
        self.assertEqual((second.bank_account, second.production_plan, second.basic_processing), (False, "non", False))

    def test_the_maturity_profile_its_ranks_and_its_typical_profile(self):
        first = reading_of(FIRST).sheets[0]

        self.assertEqual(first.index, Decimal("61.4"))
        self.assertEqual(len(first.scores), 10)
        self.assertEqual((first.scores["gouvernance"], first.scores["post_recolte"], first.scores["digitalisation"]),
                         (88, 92, 97))
        self.assertEqual((first.rank, first.ranked_among, first.regional_rank), (7, 150, 2))
        self.assertEqual(first.cluster, "Climat/environnement & Gestion")

    def test_constraints_findings_needs_and_proposed_programming(self):
        first, second = reading_of(FIRST, SECOND).sheets

        self.assertEqual(first.constraints, ["Pistes coupées en saison des pluies", "Manque de semences certifiées",
                                     "Coût du transport vers le marché"])
        self.assertEqual(first.findings, ["Registre des ventes : tenu à la main.",
                                          "Fiche de suivi de la traite : Non; caisse commune : Oui.",
                                          "Magasin réfrigéré : Non; téléphone de la coopérative : Oui."])
        self.assertEqual(first.priorities[0], {
            "rank": "P1", "domain": "transformation", "support": "Hygiène de la traite et lait caillé.",
            "modality": "Atelier pratique puis visite d'échange",
            "indicator": "Score Transformation mesuré de nouveau dans un an."})
        self.assertEqual([item["domain"] for item in first.priorities], ["transformation", "production", "commercialisation"])
        self.assertEqual((first.training_needs, second.training_needs),
                         ("fabrication du fromage", "hygiène des œufs"))
        self.assertEqual(second.constraints, ["Maladies des volailles", "Vol d’œufs sur la route du marché"])

    def test_an_unknown_region_or_value_chain_is_reported_with_the_sheet_number(self):
        reading = reading_of(FIRST, SECOND | {"region": "Littoral", "sector": "Cacao"})

        self.assertFalse(reading.ok)
        self.assertEqual(reading.problems, [
            "Fiche 02 : région inconnue « Littoral » (Extrême-Nord, Adamaoua ou Est).",
            "Fiche 02 : filière inconnue « Cacao »."])

    def test_a_sheet_with_an_incomplete_maturity_profile_is_reported(self):
        reading = reading_of(FIRST | {"scores": FIRST["scores"][:9]})

        self.assertFalse(reading.ok)
        self.assertEqual(len(reading.problems), 1)
        self.assertTrue(reading.problems[0].startswith("Fiche 01"), reading.problems[0])
        self.assertIn("profil de maturité incomplet (9 domaines sur 10)", reading.problems[0])

    def test_a_file_that_is_not_the_sheets_document_is_refused(self):
        with self.assertRaisesMessage(fiches.FicheError, "n'est pas un document Word"):
            fiches.read(io.BytesIO(b"%PDF-1.4 un autre fichier"))
        with self.assertRaisesMessage(fiches.FicheError, "Aucune fiche"):
            fiches.read(io.BytesIO(fiches_docx()))


class ImportTests(TestCase):
    def setUp(self):
        self.admin = make_user("admin.essai", perms.ADMIN)

    def apply(self, *sheets):
        return fiches.apply(reading_of(*sheets), by=self.admin)

    def test_each_sheet_becomes_a_cooperative_with_its_profile(self):
        summary = self.apply(FIRST, SECOND)

        self.assertEqual((summary.created, summary.updated), (2, 0))
        coop = Cooperative.objects.get(code="OP01")
        self.assertEqual((coop.name, coop.region, coop.department, coop.commune, coop.sector),
                         ("KOULA SOLEIL", "Adamaoua", "Vina", "Ngaoundere 3e", "lait"))
        self.assertEqual((coop.members, coop.women_members), (12, 3))
        sheet = coop.sheet
        self.assertEqual((sheet.young_members, sheet.locality, sheet.organization_type, sheet.bank_account,
                          sheet.production_plan, sheet.basic_processing),
                         (6, "KOULA-CENTRE (quartier des Puits)", "cooperative", True, "document", True))
        reference = coop.maturity.get()
        self.assertTrue(reference.is_reference)
        self.assertEqual((reference.assessed_on, reference.index, reference.scores["gouvernance"], reference.rank,
                          reference.ranked_among, reference.regional_rank, reference.source),
                         (date(2026, 9, 1), Decimal("61.4"), 88, 7, 150, 2,
                          "Analyse diagnostique ConvergeFood, septembre 2026, fiche 01"))
        self.assertEqual(coop.diagnostic.constraints[0], "Pistes coupées en saison des pluies")
        self.assertEqual(coop.diagnostic.priorities[2]["domain"], "commercialisation")
        second = Cooperative.objects.get(code="OP02")
        self.assertEqual((second.members, second.women_members, second.sheet.young_members), (8, 2, 0))
        self.assertEqual(second.partner.name, "Partenaire à préciser")

    def test_importing_again_keeps_later_assessments_and_what_the_cooperative_confirmed(self):
        self.apply(FIRST)
        coop = Cooperative.objects.get(code="OP01")
        MaturityAssessment.objects.create(cooperative=coop, assessed_on=date(2027, 3, 1), source="Évaluation de suivi",
                                          scores={"gouvernance": 95})
        sheet = coop.sheet
        sheet.locality, sheet.confirmed_at = "Quartier des Puits", dates.now()
        sheet.save()

        summary = self.apply(FIRST | {"impc": "62.0", "locality": "KOULA-CENTRE"})

        self.assertEqual((summary.created, summary.updated), (0, 1))
        self.assertEqual(coop.maturity.count(), 2)
        self.assertEqual(coop.maturity.get(is_reference=True).index, Decimal("62.0"))
        sheet.refresh_from_db()
        self.assertEqual(sheet.locality, "Quartier des Puits")

    def test_an_existing_cooperative_is_found_by_its_name_whatever_the_accents(self):
        existing = factories.cooperative(code="TCH", name="Gic les Éleveurs de Tchéré")

        self.apply(SECOND)

        self.assertFalse(Cooperative.objects.filter(code="OP02").exists())
        self.assertEqual(existing.maturity.get().index, Decimal("54.3"))

    def test_a_reading_with_problems_imports_nothing(self):
        with self.assertRaisesMessage(fiches.FicheError, "Corrigez"):
            fiches.apply(reading_of(FIRST, SECOND | {"region": "Littoral"}), by=self.admin)
        self.assertEqual(Cooperative.objects.count(), 0)

    def test_only_the_coordination_imports(self):
        with self.assertRaises(fiches.FicheError):
            fiches.apply(reading_of(FIRST), by=make_user("lecteur.essai", perms.LECTEUR))
        self.assertEqual(Cooperative.objects.count(), 0)


class ImportPageTests(TestCase):
    def test_upload_see_the_preview_then_confirm(self):
        self.client.force_login(make_user("admin.essai", perms.ADMIN))

        response = self.client.post("/import/fiches/", {
            "fichier": SimpleUploadedFile("Fiches individuelles.docx", fiches_docx(FIRST, SECOND))})

        self.assertContains(response, "2 fiches lues")
        self.assertContains(response, "KOULA SOLEIL")
        self.assertContains(response, "nouvelle coopérative, code OP01")
        response = self.client.post("/import/fiches/confirmer/", {"token": response.context["token"]}, follow=True)
        self.assertContains(response, "2 fiches importées\u00a0: 2 coopératives créées, 0 mise à jour.")
        self.assertEqual(Cooperative.objects.count(), 2)

    def test_a_document_with_problems_shows_them_and_offers_no_import(self):
        self.client.force_login(make_user("admin.essai", perms.ADMIN))

        response = self.client.post("/import/fiches/", {
            "fichier": SimpleUploadedFile("fiches.docx", fiches_docx(FIRST, SECOND | {"sector": "Cacao"}))})

        self.assertContains(response, "Fiche 02 : filière inconnue « Cacao ».")
        self.assertNotContains(response, "/import/fiches/confirmer/")

    def test_only_the_coordination_opens_the_page(self):
        for role in (perms.LECTEUR, perms.AGENCY_ADMIN, perms.AGENT):
            with self.subTest(role):
                self.client.force_login(make_user(f"essai.{role}", role))
                self.assertEqual(self.client.get("/import/fiches/").status_code, 403)
