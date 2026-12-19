"""Démonstration du module Stocks : articles et seuils (référentiel), mouvements dans le Kobo simulé."""
from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from django.conf import settings

from core import dates
from kobo.demo import demo_payload, store_submissions
from kobo.registry import get_form
from plans.models import Cooperative
from stock.models import IN, StockItem, StockMovement, StockThreshold

ITEMS_FILE = "articles_stock.csv"
THRESHOLDS_FILE = "stocks_seuils_demo.csv"
MOVEMENTS_FILE = "stocks_mouvements_demo.csv"


def _rows(name: str) -> list[dict]:
    with open(Path(settings.DEMO_DATA_DIR) / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def reset() -> None:
    StockMovement.objects.all().delete()
    StockThreshold.objects.all().delete()
    StockItem.objects.all().delete()


def movement_payloads(rows: list[dict]) -> list[dict]:
    """Mouvements du fichier → soumissions Kobo, numérotées dans l'ordre des dates (entrées avant sorties)."""
    form = get_form("stock")
    ordered = sorted(enumerate(rows), key=lambda pair: (pair[1]["date"], pair[1]["type"] != IN, pair[0]))
    payloads = []
    for number, (_index, row) in enumerate(ordered, start=1):
        day = datetime.strptime(row["date"], "%Y-%m-%d").date()
        fields = {"cooperative": row["code_cooperative"], "article": row["article"], "date_mouvement": row["date"],
                  "type_mouvement": row["type"], "motif": row["motif"], "quantite": row["quantite"],
                  "piece": row["piece"]}
        moment = dates.at_time(day, 17, 30)
        payloads.append(demo_payload(form, form.id_base + number, f"coop.{row['code_cooperative'].lower()}",
                                     fields, moment))
    return payloads


def load() -> str:
    """Sans remise à zéro, un second chargement ne change rien (mises à jour au lieu de doublons)."""
    items = [StockItem.objects.update_or_create(
        code=row["code_article"], defaults={"label": row["libelle"], "unit": row["unite"], "position": index})[0]
        for index, row in enumerate(_rows(ITEMS_FILE))]
    by_code = {item.code: item for item in items}
    coops = {coop.code: coop for coop in Cooperative.objects.all()}
    thresholds = [StockThreshold.objects.update_or_create(
        cooperative=coops[row["code_cooperative"]], item=by_code[row["article"]],
        defaults={"threshold": Decimal(row["seuil_alerte"])})[0]
        for row in _rows(THRESHOLDS_FILE) if row["code_cooperative"] in coops]
    count = store_submissions(get_form("stock"), movement_payloads(_rows(MOVEMENTS_FILE)))
    return (f"Stocks : {len(items)} articles, {len(thresholds)} seuils d'alerte ; "
            f"{count} mouvements dans le Kobo simulé.")


def checks(expected: dict) -> list:
    from core.demo import Check, _number
    from stock.services import low_stocks, stock_lines

    exp = expected["stocks"]
    coops = Cooperative.objects.all()
    soldes = {f"{line.cooperative.code}/{line.item.code}": _number(line.balance) for line in stock_lines(coops)}
    bas = sorted(({"code_cooperative": line.cooperative.code, "article": line.item.code,
                   "solde": _number(line.balance), "seuil": _number(line.threshold)} for line in low_stocks(coops)),
                 key=lambda row: (row["code_cooperative"], row["article"]))
    return [
        Check("Mouvements de stock (reçus de Kobo)", exp["mouvements"], StockMovement.objects.count()),
        Check("Soldes des stocks", exp["soldes"], soldes),
        Check("Stocks bas", exp["stocks_bas"], bas),
    ]
