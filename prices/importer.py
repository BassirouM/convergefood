"""Import d'un fichier CSV de prix, au format du fichier de démonstration (séparateur « ; »).

Chaque couple semaine et marché devient un relevé Kobo. Seuls les relevés nouveaux ou modifiés partent dans
Kobo : réimporter le même fichier ne change rien. Une seule erreur dans le fichier et rien n'est importé.
"""
from __future__ import annotations

import contextlib
import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime

from django.conf import settings
from django.db import transaction

from core import dates
from core.templatetags.fr import date_fr
from plans.models import Market
from prices.kobo import price_field
from prices.models import PriceProduct, PriceRecord
from prices.services import monday

REQUIRED = ("semaine", "code_marche", "code_produit", "prix_fcfa")
MAX_ERRORS = 15
MAX_BYTES = 2 * 1024 * 1024


@dataclass
class Survey:
    week: date
    market: Market
    prices: dict = field(default_factory=dict)  # code produit → prix
    source: str = ""

    def fields(self) -> dict:
        values = {"semaine": self.week.isoformat(), "marche": self.market.code, "source": self.source}
        values.update({price_field(code): str(price) for code, price in self.prices.items()})
        return values


@dataclass
class ParsedPrices:
    surveys: list[Survey]
    errors: list[str]
    lines: int

    @property
    def prices(self) -> int:
        return sum(len(survey.prices) for survey in self.surveys)


def _week(raw: str) -> date | None:
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw.strip(), pattern).date()
        except ValueError:
            continue
    return None


def _price(raw: str) -> int | None:
    cleaned = raw.replace("\u00a0", "").replace("\u202f", "").replace(" ", "")
    return int(cleaned) if cleaned.isdigit() and int(cleaned) > 0 else None


def _row_error(row: dict, markets: dict, products: set) -> str | None:
    week = _week(row.get("semaine") or "")
    if week is None:
        return f"semaine illisible « {row.get('semaine') or ''} » (attendu : AAAA-MM-JJ)"
    if week > dates.today():
        return f"la semaine du {date_fr(week)} est après le {date_fr(dates.today())}"
    if (row.get("code_marche") or "").strip().upper() not in markets:
        return f"marché « {row.get('code_marche') or ''} » inconnu"
    if (row.get("code_produit") or "").strip() not in products:
        return f"produit « {row.get('code_produit') or ''} » inconnu"
    if _price(row.get("prix_fcfa") or "") is None:
        return f"prix « {row.get('prix_fcfa') or ''} » à corriger : un nombre entier de FCFA plus grand que 0"
    return None


def parse_rows(rows: list[dict], first_line: int = 2) -> ParsedPrices:
    markets = {market.code: market for market in Market.objects.all()}
    products = set(PriceProduct.objects.values_list("code", flat=True))
    surveys: dict[tuple, Survey] = {}
    errors: list[str] = []
    for number, row in enumerate(rows, start=first_line):
        error = _row_error(row, markets, products)
        if error is None:
            week, market = monday(_week(row["semaine"])), markets[row["code_marche"].strip().upper()]
            survey = surveys.setdefault((week, market.code), Survey(week, market))
            code, price = row["code_produit"].strip(), _price(row["prix_fcfa"])
            if survey.prices.get(code, price) != price:
                error = f"deux prix différents pour « {code} », {market.name}, semaine du {date_fr(week)}"
            survey.prices[code] = price
            survey.source = survey.source or (row.get("source") or "").strip()[:120]
        if error:
            errors.append(f"Ligne {number}\u00a0: {error}.")
    ordered = sorted(surveys.values(), key=lambda survey: (survey.week, survey.market.position, survey.market.code))
    return ParsedPrices(ordered, errors[:MAX_ERRORS], len(rows))


def read_file(upload) -> ParsedPrices:
    raw = upload.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        return ParsedPrices([], ["Fichier trop lourd (2 Mo au plus)."], 0)
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("cp1252", errors="replace")
    header = content.splitlines()[0] if content.strip() else ""
    reader = csv.DictReader(io.StringIO(content), delimiter=";" if ";" in header else ",")
    missing = [name for name in REQUIRED if name not in (reader.fieldnames or [])]
    if missing:
        return ParsedPrices([], ["Colonnes manquantes\u00a0: " + ", ".join(missing)
                                 + ". Reprenez l'en-tête du fichier modèle."], 0)
    return parse_rows(list(reader))


def is_unchanged(survey: Survey) -> bool:
    current = dict(PriceRecord.objects.filter(week=survey.week, market=survey.market)
                   .values_list("product__code", "price"))
    return all(current.get(code) == price for code, price in survey.prices.items())


@dataclass(frozen=True)
class ImportResult:
    surveys: int
    prices: int
    sent: int
    unchanged: int


class ImportStopped(Exception):
    """Kobo a arrêté l'import. `sent` : relevés déjà partis dans le vrai Kobo, qui ne se reprennent pas."""

    def __init__(self, sent: int, reason: str):
        super().__init__(reason)
        self.sent = sent


def import_surveys(parsed: ParsedPrices, user) -> ImportResult:
    """Envoie dans Kobo les relevés nouveaux ou modifiés ; la plateforme suit (un seul circuit).

    Kobo simulé : tout ou rien. Vrai Kobo : un relevé envoyé ne se reprend pas, donc pas de transaction ; si Kobo
    arrête l'import en route, `ImportStopped` dit combien de relevés sont déjà partis."""
    from kobo.entries import record_entry
    from kobo.formats import KoboError

    live = settings.KOBO_MODE == "live"
    sent = unchanged = 0
    with contextlib.nullcontext() if live else transaction.atomic():
        for survey in parsed.surveys:
            if is_unchanged(survey):
                unchanged += 1
                continue
            try:
                record_entry("prix", user, survey.fields())
            except KoboError as error:
                raise ImportStopped(sent if live else 0, str(error)) from error
            sent += 1
    return ImportResult(len(parsed.surveys), parsed.prices, sent, unchanged)
