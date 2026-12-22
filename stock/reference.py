"""Liste de référence du module Stocks : les articles suivis dans les magasins (stock/data/articles_stock.csv)."""
from __future__ import annotations

from pathlib import Path

from django.utils.translation import gettext_lazy

from core.references import Reference, add_missing, csv_rows
from stock.models import StockItem

ITEMS_FILE = Path(__file__).resolve().parent / "data" / "articles_stock.csv"


def load_items() -> int:
    return add_missing(StockItem, csv_rows(ITEMS_FILE), "code_article",
                       lambda index, row: {"label": row["libelle"], "unit": row["unite"], "position": index})


def references() -> list[Reference]:
    return [Reference(gettext_lazy("articles de stock"), StockItem.objects.count, load_items)]
