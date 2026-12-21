"""Recette avant la production : le premier jour d'une coopérative importée, sans fiche remplie.

En production, la fiche n'est pas remplie par la démonstration : l'import Excel ne donne que les membres
et les femmes. L'administrateur de la coopérative doit voir ce qui manque et qu'il doit la compléter."""
from django.contrib.auth import get_user_model
from django.test import TestCase

from core.models import UserProfile
from plans.models import Cooperative, Partner
from registry import services
from registry.models import CooperativeSheet, SheetUpdate


class FirstDayTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        partner = Partner.objects.create(code="A", name="Partenaire A")
        cls.coop = Cooperative.objects.create(code="NEU", name="Nouvelle", sector="riz", partner=partner,
                                              members=40, women_members=12)
        cls.admin = get_user_model().objects.create_user("coop.neu")
        UserProfile.objects.create(user=cls.admin, role="cooperative", cooperative=cls.coop)
        cls.pam = get_user_model().objects.create_user("suivi.neu")
        UserProfile.objects.create(user=cls.pam, role="suivi")

    def facts(self) -> dict:
        return {line.label: line.value for line in services.facts(self.coop)}

    def test_youth_never_given_reads_not_filled_in_rather_than_zero(self):
        self.assertEqual(self.facts()["dont jeunes (moins de 35 ans)"], "non renseigné")

    def test_youth_given_as_zero_reads_zero(self):
        CooperativeSheet.objects.update_or_create(cooperative=self.coop, defaults={"young_members": 0})
        self.assertEqual(self.facts()["dont jeunes (moins de 35 ans)"], "0")

    def test_the_cooperative_is_asked_to_complete_its_sheet(self):
        # Région, filière, membres et femmes viennent de l'import ; les 12 autres informations de la fiche manquent :
        # département, arrondissement, localité, type d'organisation, enregistrement, jeunes, compte bancaire, plan de
        # production, transformation, superficie, stockage, assemblée générale.
        self.client.force_login(self.admin)
        response = self.client.get("/ma-cooperative/")
        self.assertContains(response, "Complétez la fiche de la coopérative\u00a0: 12\u00a0informations manquent")
        self.assertContains(response, 'href="/ma-cooperative/fiche/"')
        self.assertNotContains(response, "tout est à jour")

    def test_once_proposed_the_request_gives_way_to_the_wait_for_the_pam(self):
        services.propose(self.coop, {"members": 40, "women_members": 12, "young_members": 9}, by=self.admin)
        self.client.force_login(self.admin)
        response = self.client.get("/ma-cooperative/")
        self.assertNotContains(response, "Complétez la fiche")
        self.assertContains(response, "La mise à jour de la fiche attend la confirmation")

    def test_once_confirmed_by_the_pam_the_request_stops(self):
        update = services.propose(self.coop, {"members": 40, "women_members": 12, "young_members": 9}, by=self.admin)
        self.assertEqual(update.changes, {"young_members": [None, 9]})
        services.confirm(update, by=self.pam)
        self.client.force_login(self.admin)
        response = self.client.get("/ma-cooperative/")
        self.assertNotContains(response, "Complétez la fiche")
        self.assertEqual(self.facts()["dont jeunes (moins de 35 ans)"], "9")
        self.assertEqual(SheetUpdate.objects.get().status, SheetUpdate.CONFIRMED)

    def test_members_only_read_and_are_not_asked(self):
        member = get_user_model().objects.create_user("membre.neu")
        UserProfile.objects.create(user=member, role="membre", cooperative=self.coop)
        self.client.force_login(member)
        self.assertNotContains(self.client.get("/ma-cooperative/"), "Complétez la fiche")


class ChangeOrderTests(TestCase):
    """PostgreSQL range les clés d'un champ JSON à sa façon : la liste des changements suit l'ordre de la fiche."""

    def test_changes_follow_the_order_of_the_sheet_whatever_the_order_of_the_keys(self):
        partner = Partner.objects.create(code="A", name="Partenaire A")
        coop = Cooperative.objects.create(code="ORD", name="Ordre", sector="riz", partner=partner, members=10)
        update = SheetUpdate(cooperative=coop, changes={
            "last_assembly": [None, "2026-11-14"], "young_members": [None, 3], "area_ha": [None, "4.5"],
            "members": [10, 12]})
        labels = [line.label for line in services.change_lines(update)]
        self.assertEqual(labels, ["Membres", "dont jeunes (moins de 35 ans)", "Superficie cultivée",
                                  "Dernière assemblée générale"])
