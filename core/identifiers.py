"""L'identifiant d'un compte : un numéro de téléphone (coopératives), une adresse de courriel (agences et
institutions), ou un nom choisi autrefois (comptes plus anciens).

Chaque numéro a une seule forme enregistrée, « +237699112233 » : quelle que soit la façon de le taper, la
connexion, les codes et le compteur d'essais ratés retrouvent le même compte."""
from __future__ import annotations

import re

from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

COUNTRY_CODE = "237"  # Cameroun
NATIONAL = re.compile(r"[26][0-9]{8}")  # 9 chiffres : mobiles (6…) et fixes (2…)
ABROAD = re.compile(r"[0-9]{8,15}")  # indicatif du pays compris
SEPARATORS = re.compile(r"[\s.\-()/]+")
MAX_LENGTH = 150  # place prévue par Django pour un identifiant
NBSP = "\u00a0"
PHONE, EMAIL, NAME = "phone", "email", "name"


def phone(raw: str) -> str:
    """Le numéro sous sa forme enregistrée, ou une chaîne vide si ce texte n'est pas un numéro complet."""
    text = SEPARATORS.sub("", raw)
    if text.startswith("00"):
        text = "+" + text[2:]
    if text.startswith("+"):
        digits = text[1:]
        pattern, national = (NATIONAL, digits[len(COUNTRY_CODE):]) if digits.startswith(COUNTRY_CODE) else (ABROAD, digits)
        return f"+{digits}" if pattern.fullmatch(national) else ""
    if NATIONAL.fullmatch(text):
        return f"+{COUNTRY_CODE}{text}"
    if text.startswith(COUNTRY_CODE) and NATIONAL.fullmatch(text[len(COUNTRY_CODE):]):
        return f"+{text}"
    return ""


def email(raw: str) -> str:
    """L'adresse en minuscules, ou une chaîne vide si elle est incomplète ou ne peut pas servir d'identifiant."""
    text = raw.strip().lower()
    try:
        validate_email(text)
        UnicodeUsernameValidator()(text)
    except ValidationError:
        return ""
    return text if len(text) <= MAX_LENGTH else ""


def normalize(raw: str) -> str:
    """Ce qui est tapé pour se connecter, ramené à la forme enregistrée."""
    return phone(raw) or (raw.strip().lower() if "@" in raw else raw.strip())


def kind(identifier: str) -> str:
    if phone(identifier) == identifier and identifier:
        return PHONE
    return EMAIL if "@" in identifier else NAME


def display(identifier: str) -> str:
    """« 6 99 11 22 33 » pour un numéro du Cameroun ; les autres identifiants tels quels."""
    prefix = f"+{COUNTRY_CODE}"
    if kind(identifier) != PHONE or not identifier.startswith(prefix):
        return identifier
    national = identifier[len(prefix):]
    return NBSP.join([national[0], *(national[start:start + 2] for start in range(1, len(national), 2))])
