"""Démonstration du module Prix : produits (référentiel), relevés hebdomadaires dans le Kobo simulé."""
from __future__ import annotations

import csv
from pathlib import Path

from django.conf import settings

from core import dates
from kobo.demo import demo_payload, store_submissions
from kobo.registry import get_form
from prices.importer import parse_rows
from prices.models import PriceProduct, PriceRecord

PRICES_FILE = "prix_marches_demo.csv"
SURVEY_ACCOUNT = "suivi.maroua"  # compte Kobo qui envoie les relevés de la démonstration


def _rows() -> list[dict]:
    with open(Path(settings.DEMO_DATA_DIR) / PRICES_FILE, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def reset() -> None:
    PriceRecord.objects.all().delete()
    PriceProduct.objects.all().delete()


def ensure_products(rows: list[dict]) -> list[PriceProduct]:
    found: dict[str, tuple[str, str]] = {}
    for row in rows:
        found.setdefault(row["code_produit"], (row["produit"], row["unite"]))
    return [PriceProduct.objects.update_or_create(code=code, defaults={"label": label, "unit": unit, "position": index})[0]
            for index, (code, (label, unit)) in enumerate(found.items())]


def survey_payloads(rows: list[dict]) -> list[dict]:
    """Un relevé par semaine et par marché, numérotés dans l'ordre des semaines puis des marchés."""
    form = get_form("prix")
    parsed = parse_rows(rows)
    if parsed.errors:
        raise ValueError("Prix de démonstration illisibles : " + " ; ".join(parsed.errors[:3]))
    return [demo_payload(form, form.id_base + number, SURVEY_ACCOUNT, survey.fields(), dates.at_time(survey.week, 7, 30))
            for number, survey in enumerate(parsed.surveys, start=1)]


def load() -> str:
    rows = _rows()
    products = ensure_products(rows)
    count = store_submissions(get_form("prix"), survey_payloads(rows))
    return f"Prix : {len(products)} produits ; {count} relevés hebdomadaires ({len(rows)} prix) dans le Kobo simulé."


def checks(expected: dict) -> list:
    from core.demo import Check
    from plans.models import Market
    from prices.services import latest_week, price_table, strong_changes

    exp = expected["prix"]
    week = latest_week()
    table = price_table(week)
    last = {f"{cell.market.code}/{row.product.code}": cell.price for row in table.rows for cell in row.cells}
    changes = [{"marche": change.market.code, "produit": change.product.code, "semaine": change.week.isoformat(),
                "avant": change.variation.previous, "apres": change.variation.current,
                "variation_pct": float(round(change.variation.raw, 1))} for change in strong_changes(week)]
    return [
        Check("Prix relevés (reçus de Kobo)", exp["lignes"], PriceRecord.objects.count()),
        Check("Prix : semaines, marchés, produits", [exp["semaines"], exp["marches"], exp["produits"]],
              [PriceRecord.objects.values("week").distinct().count(), Market.objects.count(),
               PriceProduct.objects.count()]),
        Check("Prix de la dernière semaine", exp["dernier_releve"], last),
        Check("Variations de plus de 15 %", exp["alertes_variation_plus_15_pct"], changes),
    ]
