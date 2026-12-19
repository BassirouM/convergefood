"""Listes de référence du module Nutrition et conseils : messages à diffuser (sbcc/data/messages_sbcc.csv) et
conseils par filière (sbcc/data/conseils_filieres.csv). Leur statut dit qui doit encore les valider."""
from __future__ import annotations

from pathlib import Path

from core.references import Reference, add_missing, csv_rows
from sbcc.models import CropAdvice, SbccMessage

DATA = Path(__file__).resolve().parent / "data"
MESSAGES_FILE = DATA / "messages_sbcc.csv"
ADVICE_FILE = DATA / "conseils_filieres.csv"


def load_messages() -> int:
    return add_missing(SbccMessage, csv_rows(MESSAGES_FILE), "code", lambda index, row: {
        "theme": row["theme"], "title": row["titre"], "text": row["message"], "audience": row["public"],
        "status": row["statut"], "position": index})


def load_advice() -> int:
    return add_missing(CropAdvice, csv_rows(ADVICE_FILE), "code", lambda index, row: {
        "sector": row["filiere"], "months": row["mois"], "title": row["titre"], "text": row["conseil"],
        "stock_item": row["article_stock"], "price_product": row["produit_prix"], "status": row["statut"],
        "position": index})


def references() -> list[Reference]:
    return [Reference("messages de nutrition", SbccMessage.objects.count, load_messages),
            Reference("conseils par filière", CropAdvice.objects.count, load_advice)]
