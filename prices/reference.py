"""Liste de référence du module Prix : les produits relevés sur les marchés (prices/data/produits.csv).
Les marchés viennent du module Plans (référence commune aux plans et aux prix)."""
from __future__ import annotations

from pathlib import Path

from django.utils.translation import gettext_lazy

from core.references import Reference, add_missing, csv_rows
from prices.models import PriceProduct

PRODUCTS_FILE = Path(__file__).resolve().parent / "data" / "produits.csv"


def load_products() -> int:
    return add_missing(PriceProduct, csv_rows(PRODUCTS_FILE), "code_produit",
                       lambda index, row: {"label": row["produit"], "unit": row["unite"], "position": index})


def references() -> list[Reference]:
    return [Reference(gettext_lazy("produits des relevés de prix"), PriceProduct.objects.count, load_products)]
