"""Le profil de chaque coopérative, tiré des fiches du diagnostic.

La coopérative tient à jour sa fiche (identification, profil institutionnel) ; la coordination confirme, et corrige
elle-même une erreur. Le profil de maturité est tenu par la coordination : la situation de référence reste, chaque
évaluation de suivi s'affiche à côté. Le reste du diagnostic s'affiche tel quel ; la coopérative s'en sert pour
élaborer son plan d'engagement, et c'est elle qui choisit ses engagements.
"""
from datetime import date
from decimal import Decimal

from django.test import TestCase

from core import permissions as perms
from kobo.tests.test_kobo import make_user
from plans.models import Commitment, Cooperative
from plans.tests import factories
from registry import fiches, maturity, services
from registry.models import SheetUpdate
from registry.tests.fiches_word import FIRST, SECOND
from registry.tests.test_diagnostic_import import reading_of

SCORES = {"gouvernance": 90, "gestion": 74, "production": 47, "commercialisation": 55, "transformation": 38,
          "post_recolte": 92, "inclusion": 63, "climat": 79, "nutrition": 60, "digitalisation": 97}


def assessment_post(**changes):
    data = {"assessed_on": "2026-12-01", "source": "Évaluation de suivi", "index": "63,9", **SCORES}
    data.update(changes)
    return data


def sheet_post(coop, **changes):
    sheet = coop.sheet
    data = {"region": coop.region, "department": coop.department, "commune": coop.commune,
            "locality": sheet.locality, "sector": coop.sector, "organization_type": sheet.organization_type,
            "registration": sheet.registration, "members": coop.members, "women_members": coop.women_members,
            "young_members": sheet.young_members if sheet.young_members is not None else "",
            "bank_account": {True: "oui", False: "non"}.get(sheet.bank_account, ""),
            "production_plan": sheet.production_plan,
            "basic_processing": {True: "oui", False: "non"}.get(sheet.basic_processing, ""),
            "area_ha": "", "storage_t": "", "last_assembly": "", "note": ""}
    data.update(changes)
    return data


class ProfileBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("admin.essai", perms.ADMIN)
        fiches.apply(reading_of(FIRST, SECOND), by=cls.admin)
        cls.coop = Cooperative.objects.get(code="OP01")
        cls.coop_admin = make_user("6 77 00 00 01", perms.COOPERATIVE, cooperative=cls.coop)
        cls.member = make_user("6 77 00 00 02", perms.MEMBRE, cooperative=cls.coop)
        cls.suivi = make_user("suivi.essai", perms.SUIVI)
        cls.minader = make_user("minader.essai", perms.LECTEUR)
        cls.agency = make_user("admin.agence.essai", perms.AGENCY_ADMIN)
        cls.agent = make_user("agent.essai", perms.AGENT, partner=cls.coop.partner)
        cls.other_agent = make_user("agent.autre", perms.AGENT, partner=factories.partner("Z"))


class ProfilePageTests(ProfileBase):
    def test_the_cooperative_reads_its_profile_and_its_diagnostic(self):
        self.client.force_login(self.coop_admin)
        page = self.client.get("/ma-cooperative/profil/")

        for text in ("Profil de maturité et de potentiel", "Situation de référence",
                     "Analyse diagnostique ConvergeFood, septembre 2026", "61,4", "Gouvernance", "Post-récolte et qualité",
                     "Atouts", "Points à renforcer", "Pistes coupées en saison des pluies",
                     "Registre des ventes : tenu à la main.", "Session collective puis suivi",
                     "fabrication du fromage", "C'est la coopérative qui choisit ses engagements"):
            self.assertContains(page, text)
        self.assertNotContains(page, "Ajouter une évaluation")
        self.assertNotContains(page, "Corriger")

    def test_who_reads_the_profile_of_a_cooperative(self):
        for user in (self.admin, self.suivi, self.minader, self.agency, self.agent):
            with self.subTest(user.username):
                self.client.force_login(user)
                self.assertContains(self.client.get("/cooperatives/OP01/profil/"), "Profil de maturité et de potentiel")
        self.client.force_login(self.other_agent)
        self.assertEqual(self.client.get("/cooperatives/OP01/profil/").status_code, 404)
        self.client.force_login(self.coop_admin)  # la coopérative lit son profil sur sa propre page
        self.assertEqual(self.client.get("/cooperatives/OP01/profil/").status_code, 404)
        self.client.force_login(self.member)
        self.assertContains(self.client.get("/ma-cooperative/profil/"), "Profil de maturité et de potentiel")

    def test_the_coordination_finds_its_correction_buttons(self):
        self.client.force_login(self.admin)
        page = self.client.get("/cooperatives/OP01/profil/")

        self.assertContains(page, 'href="/cooperatives/OP01/maturite/ajouter/"')
        self.assertContains(page, 'href="/cooperatives/OP01/diagnostic/corriger/"')
        self.client.force_login(self.minader)
        self.assertNotContains(self.client.get("/cooperatives/OP01/profil/"), "/maturite/ajouter/")


class MaturityTests(ProfileBase):
    def test_a_follow_up_assessment_shows_its_change_from_the_reference(self):
        self.client.force_login(self.admin)
        response = self.client.post("/cooperatives/OP01/maturite/ajouter/", assessment_post(), follow=True)

        self.assertContains(response, "Évaluation enregistrée")
        reference, follow_up = self.coop.maturity.all()
        self.assertEqual((reference.is_reference, follow_up.is_reference), (True, False))
        page = self.client.get("/cooperatives/OP01/profil/")
        self.assertContains(page, "Évaluation de suivi, 1er décembre 2026")
        self.assertContains(page, "63,9")
        self.assertContains(page, "(+2)")  # gouvernance : 88 puis 90
        self.assertContains(page, "(+7)")  # transformation : 31 puis 38
        self.assertContains(page, "+2,5")  # indice global : 61,4 puis 63,9

    def test_strengths_and_points_to_strengthen_come_from_the_latest_assessment(self):
        maturity.record(self.coop, {"assessed_on": date(2026, 12, 1), "source": "Évaluation de suivi", "index": None,
                                    **SCORES}, by=self.admin)

        profile = maturity.profile(self.coop)

        changes = {row.key: (row.reference, row.latest, row.change, row.trend) for row in profile.rows}
        self.assertEqual(changes["transformation"], (31, 38, 7, "hausse"))
        self.assertEqual(changes["gestion"], (74, 74, 0, "stable"))
        self.assertEqual(profile.index_change, None)  # pas d'indice global à l'évaluation de suivi
        self.assertEqual([(item.label, item.score) for item in profile.strengths],
                         [("Digitalisation", 97), ("Post-récolte et qualité", 92), ("Gouvernance", 90)])
        self.assertEqual([(item.label, item.score) for item in profile.weaknesses],
                         [("Transformation", 38), ("Production", 47), ("Commercialisation", 55)])
        self.assertEqual(profile.reference.index, Decimal("61.4"))

    def test_the_rules_of_the_maturity_profile_hold_in_the_service_too(self):
        values = {"assessed_on": date(2026, 12, 1), "source": "Évaluation de suivi", "index": None, **SCORES}
        reference = self.coop.maturity.get()

        with self.assertRaisesMessage(maturity.MaturityError, "Seule la coordination"):
            maturity.record(self.coop, values, by=self.agency)
        with self.assertRaisesMessage(maturity.MaturityError, "Chaque note va de 0 à 100"):
            maturity.record(self.coop, {**values, "gestion": 120}, by=self.admin)
        with self.assertRaisesMessage(maturity.MaturityError, "Seule la coordination"):
            maturity.correct(reference, values, by=self.minader)
        with self.assertRaisesMessage(services.UpdateError, "Seule la coordination"):
            services.correct(self.coop, {"members": 14}, by=self.coop_admin)
        self.assertEqual(self.coop.maturity.count(), 1)

    def test_a_follow_up_comes_after_the_reference_and_notes_every_domain(self):
        self.client.force_login(self.admin)

        self.assertContains(self.client.post("/cooperatives/OP01/maturite/ajouter/", assessment_post(assessed_on="2026-08-01")),
                            "vient après la situation de référence")
        self.assertContains(self.client.post("/cooperatives/OP01/maturite/ajouter/", assessment_post(nutrition="")),
                            "Ce champ est obligatoire.")
        self.assertContains(self.client.post("/cooperatives/OP01/maturite/ajouter/", assessment_post(gestion="120")),
                            "inférieure ou égale à 100")
        self.assertEqual(self.coop.maturity.count(), 1)

    def test_the_coordination_corrects_the_reference_which_stays_the_reference(self):
        reference = self.coop.maturity.get()
        self.client.force_login(self.suivi)

        self.client.post(f"/cooperatives/OP01/maturite/{reference.pk}/corriger/",
                         assessment_post(assessed_on="2026-09-01", source=reference.source, index="61,4",
                                         gouvernance="85"))

        reference.refresh_from_db()
        self.assertEqual((reference.is_reference, reference.scores["gouvernance"], reference.index),
                         (True, 85, Decimal("61.4")))
        self.assertEqual(self.coop.maturity.count(), 1)

    def test_only_the_coordination_records_or_corrects_maturity(self):
        reference = self.coop.maturity.get()
        for user in (self.coop_admin, self.minader, self.agency, self.agent):
            with self.subTest(user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get("/cooperatives/OP01/maturite/ajouter/").status_code, 403)
                self.assertEqual(self.client.post(f"/cooperatives/OP01/maturite/{reference.pk}/corriger/",
                                                  assessment_post()).status_code, 403)
        self.assertEqual(self.coop.maturity.count(), 1)


class DiagnosticTests(ProfileBase):
    def test_the_coordination_corrects_the_diagnostic(self):
        self.client.force_login(self.admin)
        self.client.post("/cooperatives/OP01/diagnostic/corriger/", {
            "constraints": "Pistes coupées\n\n  Vol de bétail  \n", "findings": "Registre des ventes : à jour.",
            "training_needs": "gestion des stocks",
            "p1_domain": "production", "p1_support": "Calendrier de traite.", "p1_modality": "Conseiller sur place",
            "p1_indicator": "Score Production mesuré de nouveau.",
            "p2_domain": "", "p2_support": "", "p2_modality": "", "p2_indicator": "",
            "p3_domain": "", "p3_support": "", "p3_modality": "", "p3_indicator": ""})

        diagnostic = self.coop.diagnostic
        diagnostic.refresh_from_db()
        self.assertEqual(diagnostic.constraints, ["Pistes coupées", "Vol de bétail"])
        self.assertEqual(diagnostic.findings, ["Registre des ventes : à jour."])
        self.assertEqual(diagnostic.priorities, [{"rank": "P1", "domain": "production", "support": "Calendrier de traite.",
                                                  "modality": "Conseiller sur place",
                                                  "indicator": "Score Production mesuré de nouveau."}])
        self.assertEqual((diagnostic.training_needs, diagnostic.updated_by), ("gestion des stocks", self.admin))

    def test_only_the_coordination_corrects_the_diagnostic(self):
        for user in (self.coop_admin, self.minader, self.agency, self.agent):
            with self.subTest(user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.get("/cooperatives/OP01/diagnostic/corriger/").status_code, 403)


class SheetTests(ProfileBase):
    def test_the_sheet_shows_identification_then_institutional_profile(self):
        self.client.force_login(self.coop_admin)
        page = self.client.get("/ma-cooperative/")

        for text in ("Identification et positionnement", "Localité ou village", "KOULA-CENTRE (quartier des Puits)",
                     "Type d&#x27;organisation", "Profil institutionnel, membres et capacités de base",
                     "Compte bancaire", "Oui, document disponible", "Transformation de base",
                     'href="/ma-cooperative/profil/"'):
            self.assertContains(page, text)
        facts = {line.label: line.value for line in services.facts(self.coop)}
        self.assertEqual([facts[label] for label in ("Région", "Département", "Filière cible", "Type d'organisation",
                                                     "Compte bancaire", "Transformation de base")],
                         ["Adamaoua", "Vina", "Lait", "Coopérative", "Oui", "Oui"])
        second = Cooperative.objects.get(code="OP02")
        facts = {line.label: line.value for line in services.facts(second)}
        self.assertEqual([facts[label] for label in ("Type d'organisation", "Compte bancaire", "Plan de production",
                                                     "Transformation de base")],
                         ["GIC (groupe d'initiative commune)", "Non", "Non", "Non"])
        sections = services.fact_sections(self.coop)
        self.assertEqual([len(section.lines) for section in sections], [7, 9])
        self.assertEqual((sections[0].lines[0].label, sections[1].lines[0].label), ("Région", "Membres"))

    def test_the_cooperative_proposes_its_changes_and_the_coordination_confirms_them(self):
        self.client.force_login(self.coop_admin)
        self.client.post("/ma-cooperative/fiche/", sheet_post(self.coop, locality="Quartier des Puits", bank_account="non",
                                                              organization_type="gic", note="Nouveau quartier."))

        update = SheetUpdate.objects.get(status=SheetUpdate.PENDING)
        self.assertEqual(update.changes["bank_account"], [True, False])
        self.client.force_login(self.admin)
        self.client.post(f"/mises-a-jour/{update.pk}/confirmer/")
        sheet = self.coop.sheet
        sheet.refresh_from_db()
        self.assertEqual((sheet.locality, sheet.bank_account, sheet.organization_type), ("Quartier des Puits", False, "gic"))

    def test_the_coordination_corrects_a_sheet_at_once_and_keeps_a_trace(self):
        self.client.force_login(self.admin)
        response = self.client.post("/cooperatives/OP01/fiche/corriger/", sheet_post(self.coop, members="14"),
                                    follow=True)

        self.assertContains(response, "Fiche corrigée")
        self.coop.refresh_from_db()
        self.assertEqual(self.coop.members, 14)
        trace = SheetUpdate.objects.get()
        self.assertEqual((trace.status, trace.proposed_by, trace.decided_by, trace.changes["members"]),
                         (SheetUpdate.CONFIRMED, self.admin, self.admin, [12, 14]))

    def test_a_correction_waits_while_the_cooperative_has_an_update_pending(self):
        self.client.force_login(self.coop_admin)
        self.client.post("/ma-cooperative/fiche/", sheet_post(self.coop, locality="Quartier des Puits"))
        self.client.force_login(self.admin)

        response = self.client.post("/cooperatives/OP01/fiche/corriger/", sheet_post(self.coop, members="14"))

        self.assertContains(response, "attend votre réponse")
        self.coop.refresh_from_db()
        self.assertEqual(self.coop.members, 12)

    def test_only_the_coordination_corrects_a_sheet(self):
        for user in (self.coop_admin, self.minader, self.agency, self.agent):
            with self.subTest(user.username):
                self.client.force_login(user)
                self.assertEqual(self.client.post("/cooperatives/OP01/fiche/corriger/",
                                                  sheet_post(self.coop, members="14")).status_code, 403)
        self.coop.refresh_from_db()
        self.assertEqual(self.coop.members, 12)


class PlanHintsTests(ProfileBase):
    def test_the_plan_page_offers_the_needs_of_the_diagnostic_without_writing_the_plan(self):
        self.client.force_login(self.coop_admin)
        page = self.client.get("/ma-cooperative/plan/")

        self.assertContains(page, "Pistes du diagnostic")
        self.assertContains(page, "Transformation")
        self.assertContains(page, "C'est la coopérative qui choisit ses engagements")
        self.assertEqual(Commitment.objects.count(), 0)
