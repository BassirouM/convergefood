"""Graphiques SVG : lisibles et accessibles, sans bibliothèque JavaScript."""
from datetime import date

from django.test import SimpleTestCase

from core.charts import line_chart
from core.templatetags.fr import NBSP


class LineChartTests(SimpleTestCase):
    def test_each_month_shows_its_value_and_the_description_lists_them(self):
        svg = str(line_chart([(date(2027, 2, 1), 9), (date(2027, 3, 1), 27), (date(2027, 4, 1), 42)]))

        self.assertEqual(svg.count("<circle"), 3)
        for value in (9, 27, 42):
            self.assertIn(f">{value}{NBSP}%</text>", svg)
        self.assertIn('role="img"', svg)
        self.assertIn(f"février 2027 9{NBSP}%, mars 2027 27{NBSP}%, avril 2027 42{NBSP}%.", svg)

    def test_no_point_draws_an_empty_grid(self):
        svg = str(line_chart([]))

        self.assertNotIn("<circle", svg)
        self.assertIn("<line", svg)
