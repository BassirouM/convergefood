"""Formulaire Kobo « Relevé de prix » : une soumission = les prix d'une semaine sur un marché.

Champs : `semaine` (une date de la semaine, ramenée au lundi), `marche` (code), `prix_<produit>` (FCFA, entier),
`source`. Un produit absent n'a pas été relevé. Quand deux soumissions donnent le prix d'un même produit
pour la même semaine et le même marché, la plus récente (le plus grand `_id`) l'emporte.
"""
from __future__ import annotations

from core import dates
from core.templatetags.fr import date_fr
from core.text_db import french_order
from kobo.parsing import SubmissionError, parse_day, parse_decimal, parse_submission_time, text
from kobo.sync import CREATED, UNCHANGED, UPDATED, submission_id
from kobo.xlsform import Choice, Question, choices_from, past_date
from plans.models import Market
from prices.models import PriceProduct, PriceRecord
from prices.services import monday

PRICE_PREFIX = "prix_"
MAX_PRICE = 10_000_000


def price_field(product_code: str) -> str:
    return f"{PRICE_PREFIX}{product_code}"


def _prices(payload: dict) -> dict:
    prices = {}
    for product in PriceProduct.objects.all():
        number = parse_decimal(payload.get(price_field(product.code)))
        if number is None:
            continue
        if number <= 0 or number != number.to_integral_value() or number > MAX_PRICE:
            raise SubmissionError(f"prix à corriger pour « {product.label} » : un nombre entier de FCFA plus grand que 0")
        prices[product] = int(number)
    if not prices:
        raise SubmissionError("aucun prix dans le relevé")
    return prices


def _values(payload: dict) -> tuple:
    market = Market.objects.filter(code=text(payload, "marche").upper()).first()
    if market is None:
        raise SubmissionError(f"marché « {text(payload, 'marche')} » inconnu")
    day = parse_day(payload.get("semaine"), "semaine")
    if day > dates.today():
        raise SubmissionError(f"la semaine du {date_fr(day)} est après le {date_fr(dates.today())}")
    common = {
        "source": text(payload, "source")[:120], "kobo_id": submission_id(payload),
        "submitted_by": text(payload, "_submitted_by")[:60],
        "entered_at": parse_submission_time(payload.get("_submission_time")),
    }
    return market, monday(day), _prices(payload), common


def apply_survey(payload: dict) -> str:
    market, week, prices, common = _values(payload)
    existing = {record.product_id: record for record in PriceRecord.objects.filter(week=week, market=market)}
    created = updated = 0
    for product, price in prices.items():
        values = {"price": price, **common}
        record = existing.get(product.pk)
        if record is None:
            PriceRecord.objects.create(week=week, market=market, product=product, **values)
            created += 1
        elif (record.kobo_id or 0) > common["kobo_id"]:
            continue  # une soumission plus récente a déjà donné ce prix
        elif any(getattr(record, key) != value for key, value in values.items()):
            for key, value in values.items():
                setattr(record, key, value)
            record.save()
            updated += 1
    if created:
        return CREATED
    return UPDATED if updated else UNCHANGED


def clear() -> int:
    """Reconstruction depuis Kobo : efface la copie locale des prix (les produits restent)."""
    count = PriceRecord.objects.count()
    PriceRecord.objects.all().delete()
    return count


def xlsform() -> tuple[list[Question], list[Choice]]:
    """Le formulaire « Relevé de prix » : un prix par produit suivi, laissé vide quand il n'a pas été relevé."""
    prices = [
        Question("integer", price_field(product.code), product.label,
                 hint=f"En {product.unit}. Laissez vide si le produit n'a pas été relevé.", required=False,
                 constraint=f". > 0 and . <= {MAX_PRICE}", constraint_message="Un nombre entier de FCFA plus grand que 0.")
        for product in PriceProduct.objects.order_by("position", *french_order("label"))
    ]
    questions = [
        Question("select_one marches", "marche", "Marché"),
        past_date("semaine", "Semaine du relevé", "La semaine du relevé", hint="Une date de la semaine suffit."),
        *prices,
        Question("text", "source", "Source du relevé", hint="Par exemple : relevé de l'agent sur le marché.", required=False),
    ]
    return questions, choices_from("marches", Market.objects.order_by("position", "code").values_list("code", "name"))
