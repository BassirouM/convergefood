from datetime import date

from django.db import IntegrityError, transaction
from django.test import TestCase

from plans.models import Plan
from plans.tests import factories as f


class UniquenessTests(TestCase):
    def test_commitment_code_is_unique(self):
        f.commitment("TST-01", date(2027, 3, 31))
        with self.assertRaises(IntegrityError), transaction.atomic():
            f.commitment("TST-01", date(2027, 4, 30))

    def test_followup_kobo_id_is_unique(self):
        item = f.commitment("TST-01", date(2027, 3, 31))
        f.followup(item, date(2027, 3, 1), "en_cours", kobo_id=41730001)
        with self.assertRaises(IntegrityError), transaction.atomic():
            f.followup(item, date(2027, 3, 2), "realise", kobo_id=41730001)

    def test_one_plan_per_cooperative_and_year(self):
        coop = f.cooperative()
        Plan.objects.create(cooperative=coop, year=2027)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Plan.objects.create(cooperative=coop, year=2027)


class LabelTests(TestCase):
    def test_french_labels(self):
        item = f.commitment("TST-02", date(2027, 5, 31), domain="volumes_qualite")
        self.assertEqual(item.domain_label, "Volumes et qualité")
        self.assertEqual(item.cooperative.sector_label, "riz")
        self.assertEqual(str(item), "TST-02 : Engagement d'essai")
        visit = f.followup(item, date(2027, 4, 15), "realise", kobo_id=41730002)
        self.assertEqual(visit.state_label, "Réalisé")
