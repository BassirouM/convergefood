"""Formulaire Kobo « Séance SBCC » : une soumission = une séance de sensibilisation dans une coopérative.

Champs : `cooperative` (code), `date_seance`, `theme`, `type_seance`, `messages` (codes séparés par des espaces,
comme une question à choix multiples de Kobo), `animateur`, `femmes`, `hommes`, `jeunes` (compris dans les
femmes et les hommes), `lieu`, `notes`.
"""
from __future__ import annotations

import re

from core import dates
from core.review import PUBLISHED
from core.templatetags.fr import date_fr
from kobo.parsing import SubmissionError, parse_day, parse_decimal, parse_submission_time, text
from kobo.formats import NBSP
from kobo.sync import CREATED, UNCHANGED, UPDATED, submission_id
from kobo.xlsform import Choice, Question, choices_from, cooperative_choices, cooperative_question, past_date
from plans.models import Cooperative
from sbcc.models import FACILITATORS, KINDS, THEMES, SbccMessage, SbccSession
from sbcc.services import MAX_PEOPLE, participants_error

FIELDS = ("cooperative", "date_seance", "theme", "type_seance", "messages", "animateur", "femmes", "hommes", "jeunes",
          "lieu", "notes")
COUNTS = (("femmes", "participantes"), ("hommes", "participants"), ("jeunes", "jeunes"))


def _choice(payload: dict, key: str, choices: dict, label: str) -> str:
    value = text(payload, key)
    if value not in choices:
        raise SubmissionError(f"{label} « {value} » inconnu")
    return value


def _count(payload: dict, key: str, label: str) -> int:
    number = parse_decimal(payload.get(key))
    if number is None:
        return 0
    if number < 0 or number != number.to_integral_value() or number > MAX_PEOPLE:
        raise SubmissionError(f"nombre de {label} à corriger : un nombre entier entre 0 et {MAX_PEOPLE}")
    return int(number)


def message_codes(raw: str) -> list[str]:
    codes = []
    for code in re.split(r"[\s,;]+", raw or ""):
        code = code.strip().upper()
        if code and code not in codes:
            codes.append(code)
    return codes


def _messages(payload: dict) -> list[SbccMessage]:
    codes = message_codes(text(payload, "messages"))
    found = {message.code: message for message in SbccMessage.objects.filter(code__in=codes)}
    unknown = [code for code in codes if code not in found]
    if unknown:
        raise SubmissionError(f"message « {unknown[0]} » inconnu")
    return [found[code] for code in codes]


def _values(payload: dict) -> tuple[dict, list[SbccMessage]]:
    cooperative = Cooperative.objects.filter(code=text(payload, "cooperative").upper()).first()
    if cooperative is None:
        raise SubmissionError(f"coopérative « {text(payload, 'cooperative')} » inconnue")
    day = parse_day(payload.get("date_seance"), "date de la séance")
    if day > dates.today():
        raise SubmissionError(f"la date de la séance ({date_fr(day)}) est après le {date_fr(dates.today())}")
    women, men, youth = (_count(payload, key, label) for key, label in COUNTS)
    error = participants_error(women, men, youth)
    if error:
        raise SubmissionError(error)
    values = {
        "cooperative": cooperative, "day": day,
        "theme": _choice(payload, "theme", THEMES, "thème"),
        "kind": _choice(payload, "type_seance", KINDS, "type de séance"),
        "facilitator": _choice(payload, "animateur", FACILITATORS, "animateur"),
        "women": women, "men": men, "youth": youth,
        "place": text(payload, "lieu")[:120], "notes": text(payload, "notes")[:500],
        "submitted_by": text(payload, "_submitted_by")[:60],
        "entered_at": parse_submission_time(payload.get("_submission_time")),
    }
    return values, _messages(payload)


def apply_session(payload: dict) -> str:
    kobo_id = submission_id(payload)
    values, messages = _values(payload)
    existing = SbccSession.objects.filter(kobo_id=kobo_id).first()
    if existing is None:
        session = SbccSession.objects.create(kobo_id=kobo_id, **values)
        session.messages.set(messages)
        return CREATED
    same_messages = set(existing.messages.values_list("pk", flat=True)) == {message.pk for message in messages}
    if same_messages and all(getattr(existing, key) == value for key, value in values.items()):
        return UNCHANGED
    for key, value in values.items():
        setattr(existing, key, value)
    existing.save()
    existing.messages.set(messages)
    return UPDATED


def clear() -> int:
    """Reconstruction depuis Kobo : efface la copie locale des séances (messages et conseils restent)."""
    count = SbccSession.objects.count()
    SbccSession.objects.all().delete()
    return count


def xlsform() -> tuple[list[Question], list[Choice]]:
    """Le formulaire « Séance SBCC ». Les jeunes sont comptés parmi les femmes et les hommes."""
    people = f". >= 0 and . <= {MAX_PEOPLE}"
    whole = f"Un nombre entier entre 0 et {MAX_PEOPLE}."
    questions = [
        cooperative_question(),
        past_date("date_seance", "Date de la séance", "La date de la séance"),
        Question("select_one themes", "theme", "Thème"),
        Question("select_one types_seance", "type_seance", "Type de séance"),
        Question("select_one animateurs", "animateur", "Séance animée par"),
        Question("select_multiple messages", "messages", "Messages transmis",
                 hint="Cochez les messages abordés pendant la séance.", required=False),
        Question("integer", "femmes", "Nombre de femmes", constraint=people, constraint_message=whole),
        Question("integer", "hommes", "Nombre d'hommes", constraint=f"{people} and (. + ${{femmes}}) >= 1",
                 constraint_message=f"{whole} Une séance compte au moins une personne."),
        Question("integer", "jeunes", "Dont jeunes", hint="Les jeunes sont déjà comptés parmi les femmes et les hommes.",
                 required=False, constraint=". >= 0 and . <= ${femmes} + ${hommes}",
                 constraint_message="Pas plus de jeunes que de participants."),
        Question("text", "lieu", "Lieu", required=False),
        Question("text", "notes", "Notes", required=False, appearance="multiline"),
    ]
    messages = list(SbccMessage.objects.filter(review_status=PUBLISHED).order_by("position", "code"))
    if not messages:  # une question sans aucun choix : Kobo refuserait le formulaire
        questions = [question for question in questions if question.name != "messages"]
    choices = [
        *cooperative_choices(),
        *choices_from("themes", THEMES.items()),
        *choices_from("types_seance", KINDS.items()),
        *choices_from("animateurs", FACILITATORS.items()),
        *choices_from("messages", ((message.code, f"{THEMES.get(message.theme, message.theme)}{NBSP}: {message.title}")
                                   for message in messages)),
    ]
    return questions, choices
