"""Formulaire Kobo « Mouvement de stock » : une soumission = une entrée ou une sortie d'un article."""
from __future__ import annotations

import re
import unicodedata

from core import dates
from core.templatetags.fr import date_fr
from core.text_db import french_order
from kobo.parsing import SubmissionError, parse_day, parse_decimal, parse_submission_time, text
from kobo.sync import CREATED, UNCHANGED, UPDATED, submission_id
from kobo.xlsform import Choice, Question, choices_from, cooperative_choices, cooperative_question, past_date
from plans.models import Cooperative
from stock.models import IN, IN_REASONS, KINDS, OUT, OUT_REASONS, REASONS, StockItem, StockMovement
from stock.services import exit_error

FIELDS = ("cooperative", "article", "date_mouvement", "type_mouvement", "motif", "quantite", "piece")
BOTH_KINDS = "tous"  # un motif valable pour une entrée comme pour une sortie


def reason_code(label: str) -> str:
    """Le code d'un motif dans Kobo, sans accent ni espace : « Ajustement d'inventaire » donne « ajustement_d_inventaire »."""
    plain = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")


REASON_BY_CODE = {reason_code(label): label for label in (*IN_REASONS, *OUT_REASONS)}


def _values(payload: dict) -> dict:
    cooperative = Cooperative.objects.filter(code=text(payload, "cooperative").upper()).first()
    if cooperative is None:
        raise SubmissionError(f"coopérative « {text(payload, 'cooperative')} » inconnue")
    item = StockItem.objects.filter(code=text(payload, "article")).first()
    if item is None:
        raise SubmissionError(f"article « {text(payload, 'article')} » inconnu")
    day = parse_day(payload.get("date_mouvement"), "date du mouvement")
    if day > dates.today():
        raise SubmissionError(f"la date du mouvement ({date_fr(day)}) est après le {date_fr(dates.today())}")
    kind = text(payload, "type_mouvement")
    if kind not in KINDS:
        raise SubmissionError("type de mouvement à corriger : « entree » ou « sortie »")
    reason = REASON_BY_CODE.get(text(payload, "motif"), text(payload, "motif"))  # le code, ou le libellé d'avant
    if reason not in REASONS[kind]:
        raise SubmissionError(f"motif « {reason} » inconnu pour une {KINDS[kind].lower()}")
    quantity = parse_decimal(payload.get("quantite"))
    if quantity is None or quantity <= 0:
        raise SubmissionError("quantité à corriger : un nombre plus grand que 0")
    username = text(payload, "_submitted_by")
    return {
        "cooperative": cooperative, "item": item, "day": day, "kind": kind, "reason": reason, "quantity": quantity,
        "document": text(payload, "piece")[:120],
        "submitted_by": username[:60], "entered_at": parse_submission_time(payload.get("_submission_time")),
    }


def apply_movement(payload: dict) -> str:
    kobo_id = submission_id(payload)
    values = _values(payload)
    existing = StockMovement.objects.filter(kobo_id=kobo_id).first()
    if existing is None:
        if values["kind"] == OUT:
            error = exit_error(values["cooperative"], values["item"], values["day"], values["quantity"])
            if error:
                raise SubmissionError(error)
        StockMovement.objects.create(kobo_id=kobo_id, **values)
        return CREATED
    if all(getattr(existing, key) == value for key, value in values.items()):
        return UNCHANGED
    for key, value in values.items():
        setattr(existing, key, value)
    existing.save()
    return UPDATED


def clear() -> int:
    """Reconstruction depuis Kobo : efface la copie locale des mouvements (les articles et seuils restent)."""
    count = StockMovement.objects.count()
    StockMovement.objects.all().delete()
    return count


def _reason_choices() -> list[Choice]:
    choices = []
    for label in dict.fromkeys((*IN_REASONS, *OUT_REASONS)):  # chaque motif une fois, dans l'ordre des listes
        kinds = [kind for kind in (IN, OUT) if label in REASONS[kind]]
        choices.append(Choice("motifs", reason_code(label), label, (("pour", BOTH_KINDS if len(kinds) > 1 else kinds[0]),)))
    return choices


def xlsform() -> tuple[list[Question], list[Choice]]:
    """Le formulaire « Mouvement de stock » : la liste des motifs suit le type de mouvement choisi."""
    questions = [
        cooperative_question(),
        Question("select_one types_mouvement", "type_mouvement", "Type de mouvement"),
        Question("select_one articles", "article", "Article", appearance="minimal"),
        Question("decimal", "quantite", "Quantité", hint="Dans l'unité de l'article.", constraint=". > 0",
                 constraint_message="Un nombre plus grand que 0."),
        past_date("date_mouvement", "Date du mouvement", "La date du mouvement"),
        Question("select_one motifs", "motif", "Motif",
                 choice_filter=f"pour = ${{type_mouvement}} or pour = '{BOTH_KINDS}'"),
        Question("text", "piece", "Pièce justificative", hint="Numéro du bon, page du cahier de magasin…", required=False),
    ]
    items = StockItem.objects.order_by("position", *french_order("label"))
    choices = [
        *cooperative_choices(),
        *choices_from("types_mouvement", KINDS.items()),
        *choices_from("articles", ((item.code, f"{item.label} ({item.unit})") for item in items)),
        *_reason_choices(),
    ]
    return questions, choices
