"""Le code source ouvert : ce que publie le dépôt public, et l'archive de la page « À propos et code source ».

Les deux partent de la même liste, `source_files()`. Elle ne reprend que des fichiers suivis par git : jamais un
fichier déposé à côté du code (réglages, sauvegardes, médias). Par précaution, les fichiers qui ressemblent à des
secrets ou à des données locales sont écartés même s'ils avaient été suivis par erreur. Restent aussi hors de la
publication le kit de construction, les fichiers de suivi du chantier et les documents de gestion du projet (coût
estimatif, proposition aux partenaires). Sans git, il n'y a pas d'archive : la page le dit.
"""
from __future__ import annotations

import io
import re
import subprocess
import zipfile
from datetime import date
from functools import lru_cache
from pathlib import Path

from django.conf import settings

# Kit de construction, outillage de l'assistant et captures d'écran (produites par outils/captures.py).
BUILD_KIT = (".claude/", "outils_kit/", "CLAUDE.md", "PROMPT.md", "LANCER_LA_CONSTRUCTION.bat",
             "PREPARER_POUR_CLAUDE_DESKTOP.bat", "LISEZ-MOI.txt", "ETAT_CONSTRUCTION.txt", "journal_", "docs/captures/")
# Suivi du chantier : utile à l'équipe qui construit, pas à celle qui reprend le code.
WORK_LOG = {"SPEC.md", "PLAN.md", "PROGRESS.md", "DECISIONS.md", "REFONTE.md", "FINAL_REPORT.md"}
# Documents de gestion du projet, et l'outil qui les produit : c'est le responsable du projet qui les diffuse.
MANAGEMENT = {"docs/COUT_ESTIMATIF.md", "docs/COUT_ESTIMATIF.xlsx", "docs/PROPOSITION_PARTENAIRES.md",
              "outils/generer_cout_estimatif.py", "outils/formules_excel.py", "core/tests/test_cost_estimate.py"}
# Envoi de la copie publiée vers GitHub : n'a de sens que dans le dépôt de travail, à côté de _publication/.
PUBLISHING = {"ENVOYER_SUR_GITHUB.bat", "core/tests/test_upload_file.py"}
# Les seules captures publiées : celles que montre le fichier README.md.
README_SCREENSHOTS = {"docs/captures/tableau-de-bord-ordinateur.png", "docs/captures/tableau-de-bord-telephone.png",
                      "docs/captures/coop-accueil-telephone.png", "docs/captures/coop-mon-plan-telephone.png"}
LOCAL_DIRS = {".git", ".venv", "venv", "instance", "media", "staticfiles", "exports", "htmlcov", "__pycache__",
              "_essai_installation", ".playwright-mcp", "node_modules"}
PUBLIC_ENV_FILES = {".env.exemple"}
LOCAL_SUFFIXES = (".pyc", ".log", ".part", ".exe", ".sqlite3", ".db", ".tmp", ".pem", ".key")
GIT_LIST = ["git", "ls-files", "-z", "--cached"]
GIT_HEAD = ["git", "rev-parse", "--verify", "HEAD"]
GIT_DAY = ["git", "log", "-1", "--format=%cs"]
GIT_TIMEOUT = 20
COMMIT = re.compile(r"[0-9a-f]{40,64}")  # ce que git rend pour HEAD ; rien d'autre n'entre dans un nom de fichier
COMMIT_LENGTH = 12
ARCHIVE_PREFIX = "code-source-"


def _kept(name: str) -> bool:
    """Règle de publication d'un chemin suivi par git (chemin relatif avec des /)."""
    parts = name.split("/")
    filename = parts[-1]
    if name in README_SCREENSHOTS:
        return True
    if name.startswith(BUILD_KIT) or name in WORK_LOG or name in MANAGEMENT or name in PUBLISHING:
        return False
    if any(part in LOCAL_DIRS for part in parts[:-1]):
        return False
    if filename.startswith(".env") and filename not in PUBLIC_ENV_FILES:
        return False
    return filename != ".coverage" and not filename.endswith(LOCAL_SUFFIXES)


def _git_files(base: Path) -> list[str]:
    try:
        result = subprocess.run(GIT_LIST, cwd=base, capture_output=True, timeout=GIT_TIMEOUT, check=True)
    except (OSError, subprocess.SubprocessError):
        return []
    return [name for name in result.stdout.decode("utf-8", "replace").split(chr(0)) if name]


def source_files(base: Path | None = None) -> list[str]:
    """Chemins relatifs (avec des /) des fichiers publiés ; liste vide si git n'est pas disponible."""
    base = Path(base or settings.BASE_DIR)
    kept = []
    for name in _git_files(base):
        path = base / name
        if _kept(name) and not path.is_symlink() and path.is_file():
            kept.append(name)
    return sorted(set(kept))


@lru_cache(maxsize=1)
def head_commit() -> str:
    """Le début de l'identifiant du commit installé, lu une fois par processus ; chaîne vide sans git."""
    try:
        result = subprocess.run(GIT_HEAD, cwd=settings.BASE_DIR, capture_output=True, timeout=GIT_TIMEOUT, check=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    commit = result.stdout.decode("ascii", "replace").strip()
    return commit[:COMMIT_LENGTH] if COMMIT.fullmatch(commit) else ""


@lru_cache(maxsize=1)
def head_day() -> date | None:
    """Le jour du commit installé, lu une fois par processus ; None sans git."""
    try:
        result = subprocess.run(GIT_DAY, cwd=settings.BASE_DIR, capture_output=True, timeout=GIT_TIMEOUT, check=True)
        return date.fromisoformat(result.stdout.decode("ascii", "replace").strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _archive_path(commit: str) -> Path:
    return Path(settings.SOURCE_ARCHIVE_DIR) / f"{ARCHIVE_PREFIX}{commit}.zip"


def prepared_archive() -> Path | None:
    """Le fichier que la mise à jour a préparé pour le commit installé ; None s'il n'y en a pas."""
    commit = head_commit()
    if not commit:
        return None
    path = _archive_path(commit)
    return path if path.is_file() else None


def prepare_archive(version: str) -> Path | None:
    """Écrit sur le disque l'archive du commit installé et retire celles des commits précédents ; None sans git.

    À lancer à chaque mise à jour, avant le redémarrage du site. Sans cela, le premier téléchargement après un
    redémarrage construit l'archive : une vingtaine de secondes pendant lesquelles un hébergement à un seul
    processus ne répond à personne."""
    commit = head_commit()
    archive = source_archive(version) if commit else None
    if archive is None:
        return None
    folder = Path(settings.SOURCE_ARCHIVE_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    for older in folder.glob(f"{ARCHIVE_PREFIX}*"):
        older.unlink()
    path = _archive_path(commit)
    partial = path.with_suffix(".part")  # un téléchargement ne reçoit jamais un fichier à moitié écrit
    partial.write_bytes(archive)
    partial.replace(path)
    return path


@lru_cache(maxsize=2)
def source_archive(version: str) -> bytes | None:
    """L'archive .zip du code source, construite une fois par version dans chaque processus ; None sans git."""
    base = Path(settings.BASE_DIR)
    names = source_files(base)
    if not names:
        return None
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(base / name, f"convergefood-{version}/{name}")
    return buffer.getvalue()
