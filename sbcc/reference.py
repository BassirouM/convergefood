"""Textes d'exemple du module Nutrition et conseils, pour le site de démonstration : messages à diffuser
(sbcc/data/messages_sbcc.csv) et conseils par filière (sbcc/data/conseils_filieres.csv). Leur statut dit qui devrait
les valider.

Un site de production ne les charge pas : il ne porte que de vraies informations. Ses messages et ses conseils
viennent des agences, et la coordination les valide (« Contenus »)."""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy

from core.references import Reference, add_missing, csv_rows
from sbcc.models import CropAdvice, SbccMessage

DATA = Path(__file__).resolve().parent / "data"
MESSAGES_FILE = DATA / "messages_sbcc.csv"
ADVICE_FILE = DATA / "conseils_filieres.csv"
# Champ du modèle : colonne du fichier.
MESSAGE_FIELDS = {"theme": "theme", "title": "titre", "text": "message", "audience": "public", "status": "statut"}
ADVICE_FIELDS = {"sector": "filiere", "months": "mois", "title": "titre", "text": "conseil",
                 "stock_item": "article_stock", "price_product": "produit_prix", "status": "statut"}


def _loaded(fields: dict[str, str]):
    return lambda index, row: {**{name: row[column] for name, column in fields.items()}, "position": index}


def load_messages() -> int:
    return add_missing(SbccMessage, csv_rows(MESSAGES_FILE), "code", _loaded(MESSAGE_FIELDS))


def load_advice() -> int:
    return add_missing(CropAdvice, csv_rows(ADVICE_FILE), "code", _loaded(ADVICE_FIELDS))


def references() -> list[Reference]:
    if not settings.DEMO_MODE:
        return []
    return [Reference(gettext_lazy("messages de nutrition"), SbccMessage.objects.count, load_messages),
            Reference(gettext_lazy("conseils par filière"), CropAdvice.objects.count, load_advice)]


def _as_loaded(item, fields: dict[str, str], row: dict) -> bool:
    """L'exemple est resté tel que chargé : même texte, et personne ne l'a proposé, validé ni illustré."""
    files = [field.name for field in item._meta.get_fields() if isinstance(field, models.FileField)]
    return (all(getattr(item, name) == row[column] for name, column in fields.items())
            and item.reviewed_by_id is None and item.proposed_by_id is None and not item.organization
            and not any(getattr(item, name) for name in files))


def _remove(model, path: Path, fields: dict[str, str], used: set) -> int:
    rows = {row["code"]: row for row in csv_rows(path)}
    untouched = [item.pk for item in model.objects.filter(code__in=rows)
                 if item.pk not in used and _as_loaded(item, fields, rows[item.code])]
    model.objects.filter(pk__in=untouched).delete()
    return len(untouched)


def remove_untouched_examples(message_model, advice_model) -> tuple[int, int]:
    """Retire les textes d'exemple restés tels que chargés ; garde ce que quelqu'un a corrigé, validé, illustré ou
    utilisé dans une séance. Renvoie le nombre de messages et de conseils retirés. Les modèles sont donnés en
    argument : la mise à jour de la base (migration 0006) passe les siens."""
    used = set(message_model.objects.filter(sessions__isnull=False).values_list("pk", flat=True))
    return (_remove(message_model, MESSAGES_FILE, MESSAGE_FIELDS, used),
            _remove(advice_model, ADVICE_FILE, ADVICE_FIELDS, set()))
