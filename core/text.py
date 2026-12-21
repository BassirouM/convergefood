"""Texte en français : chercher et trier sans se soucier des accents, des majuscules, de « œ » ni des apostrophes.

`fold` donne la clé : « Éveil d’Œuvre » devient « eveil d'oeuvre ». La base de données applique la même règle avec la
transformation `plain` des champs texte (core/text_db.py) : `name__plain__contains=fold(texte_cherché)`.
"""
from __future__ import annotations

import unicodedata

APOSTROPHES = "’‘ʼ`´"
SPACES = "\u00a0\u202f\u2007\u2009"  # espaces insécables et fines : une espace ordinaire pour chercher
LIGATURES = (("œ", "oe"), ("Œ", "oe"), ("æ", "ae"), ("Æ", "ae"), ("ß", "ss"))
# Lettres sans décomposition Unicode, dont celles des langues du Cameroun : la lettre de base la plus proche.
OTHER_LETTERS = (("ɓ", "b"), ("Ɓ", "B"), ("ɗ", "d"), ("Ɗ", "D"), ("ƴ", "y"), ("Ƴ", "Y"), ("ŋ", "ng"), ("Ŋ", "Ng"),
                 ("ɛ", "e"), ("Ɛ", "E"), ("ɔ", "o"), ("Ɔ", "O"), ("ø", "o"), ("Ø", "O"), ("ł", "l"), ("Ł", "L"),
                 ("đ", "d"), ("Đ", "D"))
# Windows-1252 (PDF simples) n'a pas les espaces fines ni le trait d'union insécable : leurs proches.
WINDOWS_STAND_INS = {"\u202f": "\u00a0", "\u2007": "\u00a0", "\u2009": " ", "\u2011": "-"}


def _without_marks(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char))


def nfc(text) -> str:
    """Les accents saisis en deux caractères (« e » puis l'accent, sur certains appareils) recomposés en un seul."""
    return unicodedata.normalize("NFC", str(text or ""))


def fold(text) -> str:
    """Clé de recherche et de tri : sans accent, sans majuscule, « œ » écrit « oe », apostrophe et espaces simples."""
    text = str(text or "")
    for old in APOSTROPHES:
        text = text.replace(old, "'")
    for old in SPACES:
        text = text.replace(old, " ")
    for old, new in LIGATURES + OTHER_LETTERS:
        text = text.replace(old, new)
    return _without_marks(text).casefold()


def french_sort_key(text) -> tuple[str, str]:
    """Ordre alphabétique français : « Éleveurs » se range avec les « E », pas après « Zina »."""
    return fold(text), str(text or "")


def windows_1252(text: str) -> str:
    """Le texte avec les seuls caractères de Windows-1252 : les accents du français y sont tous ; une lettre absente
    prend sa lettre de base (« Ɓaɗi » devient « Badi ») au lieu d'un point d'interrogation."""
    others = dict(OTHER_LETTERS)
    written = []
    for char in str(text):
        char = WINDOWS_STAND_INS.get(char, char)
        try:
            char.encode("cp1252")
        except UnicodeEncodeError:
            char = others.get(char) or _without_marks(char)
        written.append(char)
    return "".join(written)
