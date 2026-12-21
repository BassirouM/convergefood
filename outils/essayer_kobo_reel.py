"""Essai de la liaison avec un vrai KoboToolbox, avec la clé rangée par ENREGISTRER_CLE_KOBO.bat.

    python outils/essayer_kobo_reel.py

Trois étapes, dans l'ordre. La suivante ne part que si la précédente a réussi.

1. Créer dans le compte Kobo les formulaires de la plateforme, ou retrouver ceux qui y sont déjà. La plateforme
   retient leurs identifiants dans sa base.
2. Vérifier que Kobo répond pour chaque formulaire, sans rien modifier.
3. Envoyer une soumission d'essai par formulaire, la relire, la valider, la faire lire par la plateforme, puis la
   supprimer.

La clé n'est jamais affichée. Les réglages de la démonstration (.env) ne sont pas touchés : la clé reste dans
instance/kobo-essai.env. Le compte rendu est gardé dans
instance/essai_kobo.txt. Code de sortie 0 si les trois étapes ont réussi.

Sur un site en ligne, la clé est dans les réglages du site : `--fichier .env` fait l'essai avec eux. Pour brancher
aussi la réception en direct, suivez plutôt docs/DEPLOIEMENT_GRATUIT.md (« Relier un vrai Kobo »).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
KEY_FILE = BASE / "instance" / "kobo-essai.env"
REPORT = BASE / "instance" / "essai_kobo.txt"
STEPS = (
    ("installer_formulaires_kobo", "créer ou retrouver les formulaires dans Kobo"),
    ("tester_kobo", "vérifier que Kobo répond pour chaque formulaire"),
    ("essayer_kobo", "envoyer, relire, valider puis supprimer une soumission d'essai par formulaire"),
)
FORM_SETTING = re.compile(r"^(KOBO_ASSET_UID(?:_[A-Z]+)?)=(\S+)$", re.MULTILINE)
MASK = "<clé masquée>"
NO_KEY = ("La clé du compte Kobo de test n'est pas enregistrée. Double-cliquez d'abord sur ENREGISTRER_CLE_KOBO.bat, "
          "puis relancez cet essai.")
OWNER_ONLY = 0o600


def read_settings(path: Path) -> dict[str, str]:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def save_settings(path: Path, changes: dict[str, str]) -> None:
    """Range ces réglages dans le fichier : une ligne déjà là est remplacée sur place, les autres lignes ne bougent
    pas. Le fichier reste lisible par son seul propriétaire."""
    lines = path.read_text(encoding="utf-8").splitlines()
    names = [line.split("=", 1)[0] for line in lines]
    changed = [f"{name}={changes[name]}" if name in changes and "=" in line else line
               for name, line in zip(names, lines)]
    added = [f"{name}={value}" for name, value in changes.items() if name not in names]
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join([*changed, *added]) + "\n")
    os.chmod(path, OWNER_ONLY)


def key_file_from(argv: list[str]) -> Path:
    """Le fichier de la clé : celui de l'essai, ou les réglages d'un site donnés par `--fichier`."""
    if not argv:
        return KEY_FILE
    if len(argv) == 2 and argv[0] == "--fichier":
        return Path(argv[1])
    sys.exit("Options : aucune (essai avec instance/kobo-essai.env), ou --fichier suivi du fichier de réglages.")


def run_command(name: str, environ: dict) -> tuple[int, str]:
    """Lance une commande de la plateforme avec ces réglages ; renvoie son code et ce qu'elle a écrit."""
    result = subprocess.run([sys.executable, "manage.py", name], cwd=BASE, env=environ, capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    return result.returncode, (result.stdout + result.stderr).strip()


def main(run=run_command, key_file: Path = KEY_FILE, report: Path = REPORT, out=print, environ=None) -> int:
    kept = read_settings(key_file)
    key = kept.get("KOBO_TOKEN", "")
    if kept.get("KOBO_MODE") != "live" or not key:
        out(NO_KEY)
        return 1
    base_environ = {**(os.environ if environ is None else environ), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    written: list[str] = []
    failed = 0
    for rank, (name, purpose) in enumerate(STEPS, start=1):
        out(f"[{rank}/{len(STEPS)}] {purpose[0].upper()}{purpose[1:]}")
        code, text = run(name, {**base_environ, **kept})
        text = text.replace(key, MASK)
        written.append(f"=== Étape {rank} : {name} (code {code})\n{text}\n")
        for line in text.splitlines():
            out(f"      {line}")
        if code:
            failed = rank
            out(f"ARRÊT à l'étape {rank} ({name}). Les étapes suivantes n'ont pas été lancées.")
            break
        found = dict(FORM_SETTING.findall(text))
        if found:
            kept = {**kept, **found}
            save_settings(key_file, found)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(written), encoding="utf-8", newline="\n")
    out("")
    out("ESSAI RÉUSSI : la plateforme et Kobo se parlent dans les deux sens." if not failed
        else "L'ESSAI N'A PAS ABOUTI.")
    out(f"Compte rendu : {report}")
    return 1 if failed else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    sys.exit(main(key_file=key_file_from(sys.argv[1:])))
