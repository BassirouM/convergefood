"""Prépare le dépôt public dans le dossier _publication/ : exactement les fichiers de `core.source.source_files()`.

Le dépôt de travail garde tout l'historique du chantier, y compris le kit de construction : il ne part jamais en
ligne. Le dépôt public reçoit une copie propre, avec un commit par version. Cet outil n'envoie rien : il écrit le
dossier, retire les fichiers qui ne sont plus publiés, puis relit le tout à la recherche d'un secret ou d'une
donnée personnelle, et s'arrête s'il en trouve.

    .venv\\Scripts\\python.exe outils\\publier.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "convergefood.settings")

TARGET = BASE_DIR / "_publication"
KEPT_IN_TARGET = ".git"  # l'historique du dépôt public : jamais touché par la copie
TEXT_SUFFIXES = {".py", ".md", ".html", ".txt", ".bat", ".sh", ".yml", ".yaml", ".json", ".css", ".js", ".svg",
                 ".toml", ".cfg", ".ini", ".exemple", ".service", ""}
# Adresses de démonstration admises : domaines réservés aux exemples, et adresses sans personne derrière. Les
# majuscules ne changent rien à une adresse : « Suivi@Exemple.org » reste une adresse d'exemple.
EXAMPLE_ADDRESS = re.compile(
    r"@(?:[\w.-]+\.)?(?:example\.(?:org|com|net)|exemple\.org)$|^noreply@|@users\.noreply\.github\.com$", re.IGNORECASE)
ADDRESS = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")
# Textes de licence des polices et des icônes : repris tels quels, avec l'adresse de leurs auteurs.
THIRD_PARTY_NOTICE = re.compile(r"^(?:LICENSE[\w.-]*|OFL\.txt)$")
SUSPECT = (
    ("clé privée", re.compile(r"BEGIN [A-Z ]*PRIVATE KEY")),
    ("jeton d'accès", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{24,}|AKIA[0-9A-Z]{16})\b")),
    ("dossier personnel", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+\w|/home/\w+/|/Users/\w+/")),
)


def copy_files(names: list[str], source: Path, target: Path) -> tuple[int, int]:
    """Met `target` à l'image de la liste : renvoie (fichiers écrits ou changés, fichiers retirés)."""
    wanted = set(names)
    written = removed = 0
    for name in names:
        content = (source / name).read_bytes()
        destination = target / name
        if not destination.exists() or destination.read_bytes() != content:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            written += 1
    for path in sorted(target.rglob("*"), reverse=True):
        relative = path.relative_to(target).as_posix()
        if relative == KEPT_IN_TARGET or relative.startswith(KEPT_IN_TARGET + "/"):
            continue
        if path.is_file() and relative not in wanted:
            path.unlink()
            removed += 1
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    return written, removed


def findings(names: list[str], folder: Path) -> list[str]:
    """Ce qui ne doit pas partir en ligne : une ligne « fichier:ligne : raison » par trouvaille."""
    found = []
    for name in names:
        filename = name.rsplit("/", 1)[-1]
        if filename.startswith(".env") and filename != ".env.exemple":
            found.append(f"{name} : fichier de réglages")
            continue
        if Path(name).suffix.lower() not in TEXT_SUFFIXES or THIRD_PARTY_NOTICE.match(filename):
            continue
        text = (folder / name).read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            reasons = [label for label, pattern in SUSPECT if pattern.search(line)]
            reasons += ["adresse de courriel" for address in ADDRESS.findall(line)
                        if not EXAMPLE_ADDRESS.search(address)][:1]
            found.extend(f"{name}:{number} : {reason}" for reason in reasons)
    return found


def main() -> int:
    import django

    django.setup()
    from core.source import source_files

    names = source_files(BASE_DIR)
    if not names:
        print("Aucun fichier à publier : git est introuvable.")
        return 1
    problems = findings(names, BASE_DIR)
    if problems:
        print("Publication arrêtée. À retirer d'abord :")
        print("\n".join(f"  {line}" for line in problems[:40]))
        return 1
    TARGET.mkdir(exist_ok=True)
    written, removed = copy_files(names, BASE_DIR, TARGET)
    print(f"_publication/ : {len(names)} fichiers, {written} écrits ou changés, {removed} retirés. Rien n'a été envoyé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
