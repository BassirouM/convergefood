"""Un texte saisi (nom, commentaire, pièce justificative) reste du texte dans un export Excel : jamais une
formule qu'Excel ou LibreOffice calculerait à l'ouverture."""
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.test import SimpleTestCase
from openpyxl import load_workbook

from core import exports

LOOKS_LIKE_FORMULAS = ['=HYPERLINK("http://exemple.invalid","Cliquez")', "=1+1", "+33 6 00", "-2+3", "@SOMME(A1:A2)"]


def written(values):
    workbook = exports.new_workbook()
    exports.add_sheet(workbook, "Essai", ["Valeur"], [[value] for value in values])
    data = BytesIO()
    workbook.save(data)
    cells = [row[0] for row in load_workbook(BytesIO(data.getvalue()))["Essai"].iter_rows(min_row=2)]
    return [cell.value for cell in cells], {cell.data_type for cell in cells}


class FormulaInjectionTests(SimpleTestCase):
    def test_a_text_that_looks_like_a_formula_stays_the_same_text(self):
        values, types = written(LOOKS_LIKE_FORMULAS)

        self.assertEqual(values, LOOKS_LIKE_FORMULAS)
        self.assertEqual(types, {"s"})

    def test_numbers_dates_and_ordinary_texts_are_kept_as_they_are(self):
        values, _types = written([Decimal("6.5"), Decimal("1500"), -3, date(2027, 4, 19), None, "Riz paddy"])

        self.assertEqual(values[:3], [6.5, 1500, -3])
        self.assertEqual(values[3].date(), date(2027, 4, 19))
        self.assertEqual(values[4:], [None, "Riz paddy"])  # une case vide reste vide
