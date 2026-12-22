"""Traductions anglaises du site : extrait les textes marqués, met à jour le catalogue, le compile.

    python outils/traductions.py              extrait, fusionne, compile, puis résume
    python outils/traductions.py --verifier   code 1 s'il manque une traduction ou si le catalogue compilé est en retard

Le français est la langue source : chaque texte de l'interface s'écrit en français dans le code et se marque pour la
traduction : {% translate "…" %}, {% blocktranslate %}…{% endblocktranslate %} ou _("…") dans les gabarits ;
gettext, gettext_lazy, ngettext, pgettext… en Python. Le catalogue anglais est locale/en/LC_MESSAGES/django.po :
la traduction de chaque texte s'écrit dans son msgstr ; ce script compile ensuite django.mo, que le site lit.
Il tient aussi locale/fr/LC_MESSAGES : les seuls textes au pluriel, pour la règle française (0 et 1 au singulier).

Les outils gettext (xgettext, msgfmt) ne sont pas nécessaires, ce qui compte sous Windows : les gabarits sont découpés
par Django lui-même (templatize, comme makemessages), le code Python par son arbre syntaxique, et le catalogue est lu,
écrit et compilé par polib (requirements-dev.txt).
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
CATALOG = BASE_DIR / "locale" / "en" / "LC_MESSAGES" / "django.po"
COMPILED = CATALOG.with_suffix(".mo")
FRENCH_CATALOG = BASE_DIR / "locale" / "fr" / "LC_MESSAGES" / "django.po"
FRENCH_COMPILED = FRENCH_CATALOG.with_suffix(".mo")
SKIPPED = {".venv", "_publication", "_essai_installation", "tests", "migrations", "outils", "deploy", "locale",
           "staticfiles", "instance", ".git", "docs", "demo", "design", "assets", "outils_kit", "__pycache__",
           "node_modules", "A_ENVOYER", "A_REMPLIR"}
# Nom de la fonction -> place des arguments : texte (s), pluriel (p), contexte (c).
PYTHON_CALLS = {
    "_": "s", "gettext": "s", "gettext_lazy": "s", "gettext_noop": "s",
    "ngettext": "sp", "ngettext_lazy": "sp", "pgettext": "cs", "pgettext_lazy": "cs",
    "npgettext": "csp", "npgettext_lazy": "csp",
}
TEMPLATE_CALLS = {"gettext": "s", "_": "s", "ngettext": "sp", "pgettext": "cs", "npgettext": "csp"}
TEMPLATE_CALL = re.compile(r"(?<![\w.])(gettext|_|ngettext|pgettext|npgettext)\s*\(")
STRING_LITERAL = re.compile(r"""\s*([uU]?(?:'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"))\s*,?""")
HEADER = {
    "Project-Id-Version": "ConvergeFood",
    "Language": "en",
    "MIME-Version": "1.0",
    "Content-Type": "text/plain; charset=UTF-8",
    "Content-Transfer-Encoding": "8bit",
    "Plural-Forms": "nplurals=2; plural=(n != 1);",
}
PLACEHOLDER = re.compile(r"%\(\w+\)[sd]|%[sd]|\{\w*\}")
# Mots d'un gabarit lisibles tels quels dans les deux langues : noms propres, sigles, réglages techniques.
NEUTRAL_WORDS = {
    "ConvergeFood", "Kobo", "KoboCollect", "KoboToolbox", "FCFA", "SBCC", "FAO", "UNEP", "UNCDF", "MINADER",
    "WhatsApp", "Excel", "PDF", "CSV", "XLSForm", "ZIP", "SMS", "QR", "OK", "GitHub", "Django", "Python", "HTTPS",
    "AGPL", "CC", "BY", "Lucide", "Atkinson", "Hyperlegible", "Français", "English",
    "noindex", "nofollow", "width", "device", "initial", "scale",
}
TEXT_ATTRIBUTES = re.compile(r"\s(title|placeholder|aria-label|alt|content|data-(?:label|empty|iphone))=\"([^\"]*)\"")
TEMPLATE_PARTS = re.compile(r"{%\s*comment\s*%}.*?{%\s*endcomment\s*%}|{#.*?#}"
                            r"|{%\s*blocktrans(?:late)?\b.*?{%\s*endblocktrans(?:late)?\s*%}"
                            r"|{%\s*block\s+(?:body_class|body_attrs|content_class)\s*%}.*?{%\s*endblock\s*%}"
                            r"|<script\b.*?</script>|<style\b.*?</style>", re.S)
TAGS = re.compile(r"{%.*?%}|{{.*?}}", re.S)
# Texte français caché dans un argument de filtre : {{ x|default:"Aucun fichier" }}, {{ n|pluriel:",x" }}.
FILTER_TEXT = re.compile(r'\|(default|pluriel|yesno):"([^"]*)"')


@dataclass(frozen=True)
class Message:
    msgid: str
    plural: str = ""
    context: str = ""


def _setup_django() -> None:
    if str(BASE_DIR) not in sys.path:
        sys.path.insert(0, str(BASE_DIR))
    import os

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "convergefood.settings")
    import django

    django.setup()


def source_files(suffix: str) -> list[Path]:
    found = []
    for path in sorted(BASE_DIR.rglob(f"*{suffix}")):
        parts = path.relative_to(BASE_DIR).parts
        if any(part in SKIPPED or part.startswith("_essai") for part in parts[:-1]):
            continue
        if suffix == ".py" and ("management" in parts or path.name == "manage.py"):
            continue
        found.append(path)
    return found


def _message(shape: str, values: list[str]) -> Message | None:
    if len(values) < len(shape):
        return None
    fields = dict(zip(shape, values))
    return Message(fields["s"], fields.get("p", ""), fields.get("c", ""))


def python_messages(path: Path) -> list[tuple[Message, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        shape = PYTHON_CALLS.get(name)
        if shape is None:
            continue
        values = []
        for arg in node.args[:len(shape)]:
            if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
                break
            values.append(arg.value)
        message = _message(shape, values)
        if message is not None and message.msgid:
            found.append((message, node.lineno))
    return found


def template_messages(path: Path) -> list[tuple[Message, int]]:
    """Django découpe le gabarit comme pour makemessages (templatize) ; on y relève les appels et leurs textes."""
    from django.utils.translation.template import templatize

    code = templatize(path.read_text(encoding="utf-8"), origin=str(path))
    found = []
    for call in TEMPLATE_CALL.finditer(code):
        shape, values, cursor = TEMPLATE_CALLS[call.group(1)], [], call.end()
        while (literal := STRING_LITERAL.match(code, cursor)) is not None:
            values.append(ast.literal_eval(literal.group(1)))
            cursor = literal.end()
        message = _message(shape, values)
        if message is not None and message.msgid:
            found.append((message, code.count("\n", 0, call.start()) + 1))
    return found


def _blank(match: re.Match) -> str:
    """Remplace un morceau par une séparation, en gardant ses retours à la ligne (numéros de ligne justes)."""
    return "\x00" + "\n" * match.group(0).count("\n")


def _readable(text: str) -> bool:
    import html

    text = " ".join(html.unescape(text.replace("\x00", " ")).split())
    text = re.sub(r"(?:^|\s)(?:data-[\w-]+|[\w-]+=\"[^\"]*\")(?=\s|$)", " ", text)  # attribut écrit dans un bloc
    return any(word not in NEUTRAL_WORDS for word in re.findall(r"[A-Za-zÀ-ÿŒœ]+", text))


def untranslated_text(source: str) -> list[tuple[int, str]]:
    """Textes d'un gabarit laissés hors de {% translate %} / {% blocktranslate %} : (ligne, texte)."""
    text = TAGS.sub(_blank, TEMPLATE_PARTS.sub(_blank, source))
    found = [(text[:m.start()].count("\n") + 1, m.group(2).replace("\x00", "…").strip())
             for m in TEXT_ATTRIBUTES.finditer(text) if _readable(m.group(2))]
    for m in FILTER_TEXT.finditer(source):
        if (" " in m.group(2)) if m.group(1) == "default" else re.search(r"[A-Za-zÀ-ÿ]", m.group(2)):
            found.append((source[:m.start()].count("\n") + 1, m.group(2)))
    text = re.sub(r"<[^>]*>", _blank, text)
    position = 0
    for piece in text.split("\x00"):
        if _readable(piece):
            found.append((text[:position].count("\n") + 1 + len(piece) - len(piece.lstrip("\n")),
                          " ".join(piece.split())))
        position += len(piece) + 1
    return sorted(found)


def extract() -> dict[Message, list[tuple[str, int]]]:
    """Chaque texte marqué, avec ses emplacements (chemin relatif, ligne)."""
    _setup_django()
    messages: dict[Message, list[tuple[str, int]]] = {}
    sources = ((template_messages, source_files(".html") + sorted((BASE_DIR / "templates").rglob("*.txt"))),
               (python_messages, source_files(".py")))
    for reader, paths in sources:
        for path in paths:
            relative = path.relative_to(BASE_DIR).as_posix()
            for message, line in reader(path):
                messages.setdefault(message, []).append((relative, line))
    return messages


def placeholders(text: str) -> list[str]:
    return sorted(PLACEHOLDER.findall(text))


def update_catalog(messages: dict[Message, list[tuple[str, int]]]):
    """Le catalogue suit le code : un texte nouveau y entre sans traduction, un texte disparu en sort."""
    import polib

    old = polib.pofile(str(CATALOG)) if CATALOG.exists() else polib.POFile()
    kept = {(entry.msgctxt or "", entry.msgid): entry for entry in old if not entry.obsolete}
    catalog = polib.POFile(wrapwidth=0)
    catalog.metadata = dict(HEADER)
    for message, places in sorted(messages.items(), key=lambda item: (item[1][0], item[0].msgid)):
        entry = kept.get((message.context, message.msgid))
        if entry is None:
            entry = polib.POEntry(msgid=message.msgid, msgstr="")
            if message.context:
                entry.msgctxt = message.context
            if message.plural:
                entry.msgid_plural = message.plural
                entry.msgstr_plural = {0: "", 1: ""}
        entry.occurrences = [(path, str(line)) for path, line in places]
        entry.flags = [flag for flag in entry.flags if flag != "python-format"]
        if "%" in message.msgid and placeholders(message.msgid):
            entry.flags.append("python-format")
        catalog.append(entry)
    return catalog


def missing(catalog) -> list:
    return [entry for entry in catalog if not entry.translated()]


def wrong_placeholders(catalog) -> list:
    wrong = []
    for entry in catalog.translated_entries():
        if entry.msgid_plural:
            pairs = [(entry.msgid, entry.msgstr_plural.get(0, "")), (entry.msgid_plural, entry.msgstr_plural.get(1, ""))]
        else:
            pairs = [(entry.msgid, entry.msgstr)]
        if any(placeholders(source) != placeholders(target) for source, target in pairs):
            wrong.append(entry)
    return wrong


def compiled_bytes(catalog) -> bytes:
    return catalog.to_binary()


def french_plurals(catalog):
    """Le français est la langue du code, sans traduction à écrire ; mais sans catalogue, un texte au pluriel suit
    la règle anglaise (« 0 demandes »). Ce petit catalogue reprend chaque pluriel avec la règle française."""
    import polib

    french = polib.POFile(wrapwidth=0)
    french.metadata = {**HEADER, "Language": "fr", "Plural-Forms": "nplurals=2; plural=(n > 1);"}
    for entry in catalog:
        if entry.msgid_plural:
            french.append(polib.POEntry(msgid=entry.msgid, msgid_plural=entry.msgid_plural, msgctxt=entry.msgctxt,
                                        msgstr_plural={0: entry.msgid, 1: entry.msgid_plural}))
    return french


def main(argv: list[str]) -> int:
    check_only = "--verifier" in argv
    catalog = update_catalog(extract())
    french = french_plurals(catalog)
    if not check_only:
        for po, path, compiled in ((catalog, CATALOG, COMPILED), (french, FRENCH_CATALOG, FRENCH_COMPILED)):
            path.parent.mkdir(parents=True, exist_ok=True)
            po.save(str(path))
            compiled.write_bytes(compiled_bytes(po))
    absent, wrong = missing(catalog), wrong_placeholders(catalog)
    stale = any(not compiled.exists() or compiled.read_bytes() != compiled_bytes(po)
                for po, compiled in ((catalog, COMPILED), (french, FRENCH_COMPILED)))
    print(f"{len(catalog)} textes à traduire, {len(catalog) - len(absent)} traduits, {len(absent)} sans traduction.")
    for entry in absent[:20]:
        print(f"  à traduire : {entry.msgid[:90]!r} ({entry.occurrences[0][0]}:{entry.occurrences[0][1]})")
    for entry in wrong[:20]:
        print(f"  variables différentes : {entry.msgid[:90]!r}")
    if stale:
        print("  un catalogue compilé (django.mo) n'est pas à jour : lancez python outils/traductions.py")
    return 1 if check_only and (absent or wrong or stale) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
