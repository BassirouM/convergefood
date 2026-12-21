"""La règle de `core.text.fold` dans la base de données : chercher et trier en français, sous SQLite comme PostgreSQL.

    Cooperative.objects.filter(name__plain__contains=fold("tchere"))   # trouve « Éleveurs de Tchéré »
    Cooperative.objects.order_by(*french_order("name"))                # « Éleveurs » avec les « E »

SQLite reçoit une fonction Python (enregistrée sur la connexion au moment de compiler la requête). PostgreSQL fait le
même travail avec REPLACE, TRANSLATE et LOWER, sans extension à installer.
"""
from __future__ import annotations

import unicodedata

from django.db.models import CharField, TextField, Transform

from core.text import APOSTROPHES, LIGATURES, OTHER_LETTERS, SPACES, fold

SQLITE_FUNCTION = "CF_FOLD"


def _translation() -> tuple[str, str]:
    """Pour TRANSLATE : chaque lettre accentuée et sa lettre de base ; les accents isolés, en fin de liste, sont
    supprimés (TRANSLATE efface un caractère qui n'a pas de correspondant)."""
    source, target = [], []
    for code in range(0xC0, 0x250):
        char = chr(code)
        base = "".join(part for part in unicodedata.normalize("NFKD", char) if not unicodedata.combining(part))
        if base != char and len(base) == 1 and base.isascii():
            source.append(char)
            target.append(base)
    for char in APOSTROPHES:
        source.append(char)
        target.append("'")
    for char in SPACES:
        source.append(char)
        target.append(" ")
    marks = "".join(chr(code) for code in range(0x300, 0x370))
    return "".join(source) + marks, "".join(target)


TRANSLATION = _translation()
REPLACEMENTS = LIGATURES + OTHER_LETTERS


def _sqlite_fold(value):
    return None if value is None else fold(value)


class Plain(Transform):
    """Le texte d'un champ sans accent, sans majuscule, « œ » écrit « oe » : `champ__plain`."""

    lookup_name = "plain"
    function = SQLITE_FUNCTION
    output_field = TextField()

    def as_sqlite(self, compiler, connection, **extra_context):
        connection.ensure_connection()
        connection.connection.create_function(SQLITE_FUNCTION, 1, _sqlite_fold, deterministic=True)
        return super().as_sql(compiler, connection, **extra_context)

    def as_postgresql(self, compiler, connection, **extra_context):
        sql, params = compiler.compile(self.lhs)
        params = list(params)
        for old, new in REPLACEMENTS:
            sql = f"REPLACE({sql}, %s, %s)"
            params += [old, new]
        source, target = TRANSLATION
        return f"LOWER(TRANSLATE({sql}, %s, %s))", (*params, source, target)


def french_order(field: str) -> tuple:
    """Pour order_by : l'ordre alphabétique français, puis le texte exact pour départager."""
    return Plain(field), field


CharField.register_lookup(Plain)
TextField.register_lookup(Plain)
