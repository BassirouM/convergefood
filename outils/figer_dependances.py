"""Écrit requirements.lock.txt : les versions exactes des paquets de l'application, telles qu'elles sont installées
et essayées ici. Les outils de développement (Playwright, serveur PostgreSQL d'essai) n'y sont pas.

    .venv/Scripts/python.exe outils/figer_dependances.py

Aucun accès au réseau : la liste vient de l'environnement Python de ce dossier.
"""
from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

try:  # la bibliothèque qui lit les exigences des paquets est livrée avec pip
    from pip._vendor.packaging.requirements import Requirement
except ImportError:  # pragma: no cover
    raise SystemExit("pip est introuvable dans cet environnement Python.")

PROJECT = Path(__file__).resolve().parent.parent
SOURCES = ("requirements.txt", "requirements-prod.txt")
TARGET = PROJECT / "requirements.lock.txt"
LINUX = {"sys_platform": "linux", "platform_system": "Linux", "os_name": "posix"}
WINDOWS = {"sys_platform": "win32", "platform_system": "Windows", "os_name": "nt"}
WINDOWS_MARKER = 'sys_platform == "win32"'


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def declared(path: Path) -> list[Requirement]:
    """Les paquets demandés par un fichier requirements (les lignes « -r » renvoient à un fichier déjà lu)."""
    lines = (line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [Requirement(line) for line in lines if line and not line.startswith("-")]


def applies(requirement: Requirement, extras: frozenset[str], platform: dict) -> bool:
    if requirement.marker is None:
        return True
    return any(requirement.marker.evaluate({**platform, "extra": extra}) for extra in (extras or {""}))


def resolve() -> tuple[dict[str, tuple[str, bool]], set[str]]:
    """Renvoie (nom canonique -> (« nom==version », pour Windows seulement), paquets propres à Linux non figés)."""
    pending = [(requirement, False) for source in SOURCES for requirement in declared(PROJECT / source)]
    pinned: dict[str, tuple[str, bool]] = {}
    linux_only: set[str] = set()
    seen: set[tuple[str, frozenset[str], bool]] = set()
    while pending:
        requirement, windows_only = pending.pop()
        extras = frozenset(requirement.extras)
        key = (canonical(requirement.name), extras, windows_only)
        if key in seen:
            continue
        seen.add(key)
        try:
            distribution = metadata.distribution(requirement.name)
        except metadata.PackageNotFoundError:
            raise SystemExit(f"Paquet non installé : {requirement.name}. "
                             "Lancez d'abord : python -m pip install -r requirements-prod.txt")
        previous = pinned.get(key[0])
        only_windows = windows_only if previous is None else (previous[1] and windows_only)
        pinned[key[0]] = (f"{distribution.metadata['Name']}=={distribution.version}", only_windows)
        for text in distribution.requires or []:
            child = Requirement(text)
            here, on_linux = applies(child, extras, WINDOWS), applies(child, extras, LINUX)
            if on_linux and not here:
                linux_only.add(child.name)
            if here:
                pending.append((child, windows_only or not on_linux))
    return pinned, linux_only - {name for name in linux_only if canonical(name) in pinned}


def main() -> int:
    if sys.platform != "win32":
        raise SystemExit("Cet outil compare Windows et Linux depuis Windows : lancez-le sur l'ordinateur de travail.")
    pinned, linux_only = resolve()
    lines = [
        "# Versions exactes de l'application, telles qu'elles ont été installées et essayées.",
        f"# Écrit par outils/figer_dependances.py avec Python {sys.version_info.major}.{sys.version_info.minor}"
        " ; ne pas modifier à la main.",
        "# Production : python -m pip install -r requirements.lock.txt",
        "",
    ]
    lines += [f"{line} ; {WINDOWS_MARKER}" if windows_only else line for _, (line, windows_only) in sorted(pinned.items())]
    if linux_only:
        lines += ["", "# Paquets propres à Linux, que pip choisira lui-même : " + ", ".join(sorted(linux_only))]
    TARGET.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{TARGET.name} : {len(pinned)} paquets figés."
          + (f" Non figés (Linux seulement) : {', '.join(sorted(linux_only))}." if linux_only else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
