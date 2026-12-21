"""Écrit des réglages dans un fichier .env sans toucher aux autres lignes ; le fichier reste lisible par son compte seul.

Sert à ranger la clé d'API de Kobo (`enregistrer_cle_kobo`) et la clé de réception en direct
(`installer_formulaires_kobo --fichier .env`). Aucune valeur n'est jamais affichée.
"""
import os
from pathlib import Path

# Lisible par le compte qui l'a écrit, seul (sans effet sous Windows, où le dossier du compte protège).
OWNER_ONLY_FILE = 0o600
OWNER_ONLY_FOLDER = 0o700


def save(path: Path, values: dict[str, str]) -> None:
    """Écrit ces réglages dans le fichier ; les autres lignes (secrets du site, identifiants des formulaires) sont
    gardées."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept = [line for line in lines if line.split("=", 1)[0] not in values]
    text = "\n".join([*kept, *(f"{name}={value}" for name, value in values.items())]) + "\n"
    path.parent.mkdir(mode=OWNER_ONLY_FOLDER, parents=True, exist_ok=True)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY_FILE)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    os.chmod(path, OWNER_ONLY_FILE)  # un fichier déjà là peut avoir des droits plus larges
