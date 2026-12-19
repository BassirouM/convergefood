"""Lecture des réponses Kobo : toutes arrivent en chaînes, un champ vide est absent."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation


class SubmissionError(Exception):
    """Soumission refusée ; le message dit quoi corriger dans Kobo."""


def json_body(request) -> dict | None:
    """Le corps d'une requête quand c'est un objet JSON ; None sinon."""
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def text(payload: dict, key: str) -> str:
    value = payload.get(key)
    return "" if value is None else str(value).strip()


def parse_decimal(value) -> Decimal | None:
    """« 6,5 », « 6.5 » ou « 1 500 » ; absent ou vide : None."""
    if value is None:
        return None
    raw = str(value).strip().replace(" ", "").replace(" ", "").replace(" ", "").replace(",", ".")
    if not raw:
        return None
    try:
        number = Decimal(raw)
    except InvalidOperation as error:
        raise SubmissionError(f"valeur illisible « {value} »") from error
    if not number.is_finite():
        raise SubmissionError(f"valeur illisible « {value} »")
    return number


def parse_day(value, label: str = "date") -> date:
    raw = "" if value is None else str(value).strip()
    try:
        return date.fromisoformat(raw[:10])
    except ValueError as error:
        raise SubmissionError(f"{label} illisible « {raw} »") from error


def parse_submission_time(value) -> datetime | None:
    """`_submission_time` de Kobo : heure UTC sans fuseau."""
    raw = "" if value is None else str(value).strip()
    if not raw:
        return None
    try:
        moment = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def decimal_text(value: Decimal) -> str:
    """6.50 → « 6.5 », 10 → « 10 » : la forme enregistrée par Kobo."""
    return format(value.normalize(), "f")
