"""Les formulaires Kobo de la plateforme au format XLSForm, prêts à déposer dans Kobo ou dans MoDa.

Un fichier par formulaire, qui se suffit : les listes (coopératives, engagements, articles, marchés, messages)
viennent de la plateforme et sont écrites dans la feuille « choices ». Aucune question n'est dans un groupe :
la plateforme lit chaque réponse par son nom. Chaque module décrit son formulaire (fonction nommée dans
`kobo/registry.py`, champ `xlsform`) ; ce fichier-ci l'écrit au format de Kobo.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import astuple, dataclass
from importlib import import_module

from django.utils import translation

from core import dates
from kobo.registry import KoboForm
from plans.models import Cooperative

NOT_AFTER_TODAY = ". <= today()"
SURVEY_COLUMNS = ("type", "name", "label", "hint", "required", "constraint", "constraint_message", "choice_filter",
                  "appearance", "parameters")
CHOICE_COLUMNS = ("list_name", "name", "label")
SETTINGS_COLUMNS = ("form_title", "form_id", "version")
# Champs que le téléphone remplit seul : début et fin de la saisie, date du jour, compte. La plateforme les envoie
# aussi quand la saisie est faite chez elle (voir `kobo/simulation.py`).
METADATA = ("start", "end", "today", "username")
# Les deux formes de filtre de nos formulaires : « colonne=${question} » et « colonne = 'valeur' », reliées par « or ».
FILTER_TEST = re.compile(r"^\s*(\w+)\s*=\s*(?:\$\{(\w+)\}|'([^']*)')\s*$")
SAMPLE_NUMBER = "5"
SELECTS = ("select_one", "select_multiple")
COOPERATIVES = "cooperatives"  # la liste que presque tous les formulaires proposent


@dataclass(frozen=True)
class Question:
    type: str  # « text », « date », « select_one etats »…
    name: str
    label: str
    hint: str = ""
    required: bool = True
    constraint: str = ""
    constraint_message: str = ""
    choice_filter: str = ""
    appearance: str = ""
    parameters: str = ""


@dataclass(frozen=True)
class Choice:
    list_name: str
    name: str
    label: str
    filters: tuple[tuple[str, str], ...] = ()  # colonnes en plus : elles servent à filtrer la liste par une réponse


@dataclass(frozen=True)
class Definition:
    form: KoboForm
    questions: tuple[Question, ...]
    choices: tuple[Choice, ...]


def past_date(name: str, label: str, subject: str, hint: str = "") -> Question:
    return Question("date", name, label, hint=hint, constraint=NOT_AFTER_TODAY,
                    constraint_message=f"{subject} ne peut pas être après aujourd'hui.")


def choices_from(list_name: str, pairs) -> list[Choice]:
    return [Choice(list_name, str(name), str(label)) for name, label in pairs]


def cooperative_question() -> Question:
    return Question(f"select_one {COOPERATIVES}", "cooperative", "Coopérative", appearance="minimal")


def cooperative_choices() -> list[Choice]:
    return choices_from(COOPERATIVES, Cooperative.objects.values_list("code", "name"))


def definition(form: KoboForm) -> Definition:
    module_path, _, name = form.xlsform.rpartition(".")
    with translation.override("fr"):  # les formulaires Kobo restent en français, quelle que soit la langue de la page
        questions, choices = getattr(import_module(module_path), name)()
    return Definition(form, tuple(questions), tuple(choices))


def empty_lists(definition: Definition) -> list[str]:
    """Les listes qu'une question propose et qui n'ont aucune réponse : Kobo refuserait le formulaire."""
    filled = {choice.list_name for choice in definition.choices}
    asked = {question.type.partition(" ")[2] for question in definition.questions
             if question.type.partition(" ")[0] in SELECTS}
    return sorted(asked - filled)


def fingerprint(definition: Definition) -> str:
    """Empreinte de ce que le formulaire demande et propose. Elle change dès qu'une question, une réponse possible ou
    le titre change : la plateforme sait ainsi que le formulaire déposé dans Kobo n'est plus à jour."""
    form = definition.form
    content = [form.kobo_title, form.id_string, [astuple(question) for question in definition.questions],
               [astuple(choice) for choice in definition.choices]]
    return hashlib.sha256(json.dumps(content, ensure_ascii=False).encode("utf-8")).hexdigest()


def offered(definition: Definition, question: Question, answers: dict) -> list[Choice]:
    """Les réponses que le téléphone propose à cette question, compte tenu des réponses déjà données."""
    list_name = question.type.partition(" ")[2]
    choices = [choice for choice in definition.choices if choice.list_name == list_name]
    if not question.choice_filter:
        return choices
    tests = []
    for part in question.choice_filter.split(" or "):
        match = FILTER_TEST.match(part)
        if match is None:
            raise ValueError(f"Filtre de choix non reconnu : {question.choice_filter}")
        column, reference, literal = match.groups()
        tests.append((column, answers.get(reference, "") if reference else literal))
    return [choice for choice in choices if any(dict(choice.filters).get(column) == value for column, value in tests)]


def sample_answers(definition: Definition, day: str, note: str = "Essai") -> dict[str, str]:
    """Une soumission comme un téléphone la produit : la première réponse possible à chaque question, sans photo."""
    answers: dict[str, str] = {}
    for question in definition.questions:
        kind = question.type.partition(" ")[0]
        if kind in SELECTS:
            possible = offered(definition, question, answers)
            if not possible:
                raise ValueError(f"Aucune réponse possible à la question « {question.name} » de « {definition.form.title} ».")
            answers[question.name] = possible[0].name
        elif kind == "date":
            answers[question.name] = day
        elif kind in ("integer", "decimal"):
            answers[question.name] = SAMPLE_NUMBER
        elif kind == "text":
            answers[question.name] = note
    return answers


def default_version() -> str:
    return f"{dates.today():%Y%m%d}01"


def _answer(question: Question, column: str) -> str:
    if column == "required":
        return "yes" if question.required else ""
    return getattr(question, column)


def _fill(sheet, rows) -> None:
    for row in rows:
        sheet.append(["" if value is None else str(value) for value in row])
    for line in sheet.iter_rows():
        for cell in line:
            if isinstance(cell.value, str) and cell.value.startswith("="):
                cell.data_type = "s"  # un texte venu de la plateforme n'est jamais une formule


def workbook_bytes(definition: Definition, version: str = "") -> bytes:
    """Le classeur XLSForm du formulaire : feuilles « survey », « choices » et « settings »."""
    from openpyxl import Workbook  # chargé seulement quand on écrit un fichier

    book = Workbook()
    survey = book.active
    survey.title = "survey"
    _fill(survey, [SURVEY_COLUMNS, *([name, name] for name in METADATA),
                   *([_answer(question, column) for column in SURVEY_COLUMNS] for question in definition.questions)])
    filters = sorted({column for choice in definition.choices for column, _ in choice.filters})
    rows = [[*CHOICE_COLUMNS, *filters]]
    for choice in definition.choices:
        extra = dict(choice.filters)
        rows.append([choice.list_name, choice.name, choice.label, *(extra.get(column, "") for column in filters)])
    _fill(book.create_sheet("choices"), rows)
    form = definition.form
    _fill(book.create_sheet("settings"), [SETTINGS_COLUMNS, [form.kobo_title, form.id_string, version or default_version()]])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
