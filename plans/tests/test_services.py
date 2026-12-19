"""Règles de calcul sur un petit jeu construit dans le test."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase, override_settings

from plans import services
from plans.models import Cooperative
from plans.tests import factories as f

D = date(2027, 4, 19)


@override_settings(DEMO_TODAY=D)
class CommitmentStatusTests(TestCase):
    def setUp(self):
        self.coop = f.cooperative("TST", "Essai")

    def status(self, item, at=None):
        return services.statuses_for([item], at=at)[item.pk]

    def test_due_today_is_not_late(self):
        item = f.commitment("TST-01", D)
        f.followup(item, date(2027, 4, 1), "en_cours")
        status = self.status(item)
        self.assertEqual(status.category, "en_cours")
        self.assertEqual(status.days_late, 0)

    def test_due_yesterday_is_one_day_late(self):
        item = f.commitment("TST-02", D - timedelta(days=1))
        f.followup(item, date(2027, 4, 1), "en_cours")
        status = self.status(item)
        self.assertEqual(status.category, "en_retard")
        self.assertEqual(status.days_late, 1)

    def test_not_started_and_past_due_is_late(self):
        item = f.commitment("TST-03", date(2027, 3, 31))
        f.followup(item, date(2027, 2, 10), "pas_commence")
        self.assertEqual(self.status(item).category, "en_retard")
        self.assertEqual(self.status(item).days_late, 19)

    def test_abandoned_is_never_late(self):
        item = f.commitment("TST-04", date(2027, 1, 31))
        f.followup(item, date(2027, 2, 1), "abandonne")
        status = self.status(item)
        self.assertEqual(status.category, "abandonne")
        self.assertEqual(status.days_late, 0)
        self.assertFalse(status.near_due)

    def test_done_is_never_late(self):
        item = f.commitment("TST-05", date(2027, 1, 31))
        f.followup(item, date(2027, 2, 15), "realise")
        self.assertEqual(self.status(item).category, "realise")

    def test_near_due_within_14_days_but_not_15(self):
        near = f.commitment("TST-06", D + timedelta(days=14))
        far = f.commitment("TST-07", D + timedelta(days=15))
        statuses = services.statuses_for([near, far])
        self.assertTrue(statuses[near.pk].near_due)
        self.assertEqual(statuses[near.pk].days_left, 14)
        self.assertFalse(statuses[far.pk].near_due)

    def test_value_is_last_non_empty_value(self):
        item = f.commitment("TST-08", date(2027, 6, 30), target=10, unit="t")
        f.followup(item, date(2027, 3, 12), "en_cours", value="2")
        f.followup(item, date(2027, 4, 15), "en_cours", value="6.5")
        f.followup(item, date(2027, 4, 16), "en_cours", value=None)
        status = self.status(item)
        self.assertEqual(status.value, Decimal("6.5"))
        self.assertEqual(status.last_visit, date(2027, 4, 16))

    def test_no_visit_means_not_started(self):
        item = f.commitment("TST-09", date(2027, 5, 31))
        status = self.status(item)
        self.assertEqual(status.state, "pas_commence")
        self.assertEqual(status.category, "pas_commence")
        self.assertIsNone(status.last_visit)

    def test_followups_after_the_date_are_ignored(self):
        item = f.commitment("TST-10", date(2027, 5, 31))
        f.followup(item, date(2027, 4, 20), "realise")
        self.assertEqual(self.status(item).category, "pas_commence")

    def test_same_day_visits_are_ordered_by_submission_time_then_id(self):
        item = f.commitment("TST-11", date(2027, 5, 31))
        early = datetime(2027, 4, 2, 8, 0, tzinfo=timezone.utc)
        late = datetime(2027, 4, 2, 15, 0, tzinfo=timezone.utc)
        f.followup(item, date(2027, 4, 2), "realise", submitted_at=late, kobo_id=2)
        f.followup(item, date(2027, 4, 2), "en_cours", submitted_at=early, kobo_id=1)
        self.assertEqual(self.status(item).state, "realise")


@override_settings(DEMO_TODAY=D)
class DashboardDataTests(TestCase):
    """Deux coopératives, cinq engagements."""

    def setUp(self):
        self.a = f.cooperative("AAA", "Alpha", partner_code="A", commune="Yagoua", members=50, women_members=30)
        self.b = f.cooperative("BBB", "Bêta", partner_code="B", commune="Kousseri", members=30, women_members=10)
        a1 = f.commitment("AAA-01", date(2027, 3, 31), coop=self.a, domain="pratiques")
        a2 = f.commitment("AAA-02", date(2027, 4, 9), coop=self.a, domain="gouvernance")
        a3 = f.commitment("AAA-03", date(2027, 4, 30), coop=self.a, domain="pratiques")
        b1 = f.commitment("BBB-01", date(2027, 3, 15), coop=self.b, domain="gouvernance")
        b2 = f.commitment("BBB-02", date(2027, 6, 30), coop=self.b, domain="nutrition")
        f.followup(a1, date(2027, 2, 20), "realise")
        f.followup(a2, date(2027, 3, 20), "en_cours")
        f.followup(a3, date(2027, 4, 10), "en_cours")
        f.followup(b1, date(2027, 3, 1), "en_cours")
        f.followup(b2, date(2027, 3, 1), "realise")

    def data(self, **kwargs):
        return services.dashboard_data(Cooperative.objects.all(), **kwargs)

    def test_counts_and_progress(self):
        data = self.data()
        self.assertEqual(data.coops_total, 2)
        self.assertEqual(data.plans_loaded, 2)
        self.assertEqual(data.engagements, 5)
        self.assertEqual(data.by_category["realise"], 2)
        self.assertEqual(data.by_category["en_retard"], 2)
        self.assertEqual(data.by_category["en_cours"], 1)
        self.assertEqual(data.by_category["pas_commence"], 0)
        self.assertEqual(data.progress_pct, 40)
        self.assertEqual(data.members, 80)
        self.assertEqual(data.women_members, 40)

    def test_late_rows_sorted_by_days_then_name(self):
        data = self.data()
        self.assertEqual([row.commitment.code for row in data.late_rows], ["BBB-01", "AAA-02"])
        self.assertEqual([row.days for row in data.late_rows], [35, 10])
        self.assertEqual(data.late_coops, 2)

    def test_no_visit_rows(self):
        data = self.data()
        self.assertEqual([(row.cooperative.code, row.days) for row in data.no_visit_rows], [("BBB", 49)])

    def test_by_coop_and_by_domain(self):
        data = self.data()
        self.assertEqual([(row.cooperative.code, row.pct) for row in data.by_coop], [("BBB", 50), ("AAA", 33)])
        domains = {row.domain: (row.done, row.total, row.pct) for row in data.by_domain}
        self.assertEqual(domains["pratiques"], (1, 2, 50))
        self.assertEqual(domains["gouvernance"], (0, 2, 0))
        self.assertEqual(domains["nutrition"], (1, 1, 100))
        self.assertEqual(domains["femmes_jeunes"], (0, 0, 0))

    def test_monthly_points_until_month_of_d(self):
        points = self.data().monthly
        self.assertEqual([(p.month, p.done, p.pct) for p in points],
                         [(date(2027, 2, 1), 1, 20), (date(2027, 3, 1), 2, 40), (date(2027, 4, 1), 2, 40)])

    def test_near_rows(self):
        data = self.data()
        self.assertEqual([row.commitment.code for row in data.near_rows], ["AAA-03"])
        self.assertEqual(data.near_rows[0].days, 11)

    def test_domain_filter_reduces_everything(self):
        data = self.data(domain="gouvernance")
        self.assertEqual(data.engagements, 2)
        self.assertEqual(data.progress_pct, 0)
        self.assertEqual(len(data.late_rows), 2)

    def test_computed_at_end_of_march(self):
        data = self.data(at=date(2027, 3, 31))
        self.assertEqual(data.by_category["realise"], 2)
        self.assertEqual(data.by_category["en_retard"], 1)
        self.assertEqual(data.progress_pct, 40)

    def test_empty_selection_has_no_division_by_zero(self):
        data = services.dashboard_data(Cooperative.objects.none())
        self.assertEqual(data.engagements, 0)
        self.assertEqual(data.progress_pct, 0)
        self.assertEqual(data.monthly, [])

    def test_cooperative_progress(self):
        self.assertEqual(services.cooperative_progress(self.a), (1, 3, 33))
