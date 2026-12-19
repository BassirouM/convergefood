"""Lance les tests de l'application sur un vrai PostgreSQL, sans rien installer sur l'ordinateur.

Le serveur PostgreSQL vient du paquet `pixeltable-pgserver`, installé dans `.venv`. Ses données et ses fichiers
temporaires vont dans `_essai_pg/` (ignoré par git), supprimé à la fin. Le serveur est arrêté à la fin, même si des
tests échouent ou dépassent le délai. Si l'essai est coupé de force, relancez-le : il arrête le serveur resté
allumé et repart d'un dossier neuf.

    .venv\\Scripts\\python.exe -m pip install -r requirements-prod.txt pixeltable-pgserver
    .venv\\Scripts\\python.exe outils\\essai_postgresql.py            (toute la suite)
    .venv\\Scripts\\python.exe outils\\essai_postgresql.py kobo stock  (quelques applications)
    .venv\\Scripts\\python.exe outils\\essai_postgresql.py --sauvegarde (sauvegarde puis restauration)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "_essai_pg"
DATA = WORK / "data"
TEST_LIMIT_SECONDS = 45 * 60  # la suite complète prend une dizaine de minutes ; au-delà, quelque chose est bloqué
STOP_LIMIT_SECONDS = 60
DELETE_TRIES = 10  # sous Windows, les fichiers du serveur sont libérés un instant après son arrêt
TIMED_OUT = 124
BACKUP_FLAG = "--sauvegarde"
STEP_LIMIT_SECONDS = 10 * 60
RESTORED_DATABASE = "essai_restauration"
TRIAL_USER = "sauvegarde.essai"
MISSING = ("Il manque un paquet. Installez-les dans .venv :\n"
           "  python -m pip install -r requirements-prod.txt pixeltable-pgserver")


def keep_temporary_files_in(folder: Path) -> None:
    """Le serveur embarqué écrit des fichiers temporaires : on les garde dans le dossier du projet."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("TMP", "TEMP", "TMPDIR"):
        os.environ[name] = str(folder)
    tempfile.tempdir = None  # relu à la prochaine demande


def stop_with_pg_ctl(bin_path: Path, data: Path = DATA) -> None:
    """Arrêt demandé directement à PostgreSQL, si un serveur tourne encore sur le dossier d'essai."""
    if not (data / "postmaster.pid").exists():
        return
    pg_ctl = shutil.which("pg_ctl", path=str(bin_path))
    if pg_ctl is None:
        print(f"pg_ctl introuvable dans {bin_path} : arrêtez les processus postgres à la main.")
        return
    subprocess.run([pg_ctl, "stop", "-D", str(data), "-m", "fast", "-w", "-t", str(STOP_LIMIT_SECONDS)],
                   check=False, capture_output=True)


def delete_work_folder(work: Path = WORK) -> bool:
    for _ in range(DELETE_TRIES):
        shutil.rmtree(work, ignore_errors=True)
        if not work.exists():
            return True
        time.sleep(1)
    return False


def run_tests(labels: list[str], database_url: str) -> int:
    command = [sys.executable, "manage.py", "test", "--noinput", *labels]
    try:
        return subprocess.run(command, cwd=ROOT, env=dict(os.environ, DATABASE_URL=database_url), check=False,
                              timeout=TEST_LIMIT_SECONDS).returncode
    except subprocess.TimeoutExpired:
        print(f"Tests arrêtés : ils ont dépassé {TEST_LIMIT_SECONDS // 60} minutes.")
        return TIMED_OUT


def manage(arguments: list[str], environment: dict) -> None:
    subprocess.run([sys.executable, "manage.py", *arguments], cwd=ROOT, env=environment, check=True,
                   timeout=STEP_LIMIT_SECONDS)


def check_backup(server, bin_path: Path) -> int:
    """Sauvegarde par la commande de l'application, restauration dans une base neuve, relecture d'un compte."""
    suffix = ".exe" if os.name == "nt" else ""
    environment = dict(os.environ, DATABASE_URL=server.get_uri(), PG_DUMP=str(bin_path / f"pg_dump{suffix}"))
    folder = WORK / "sauvegardes"
    manage(["migrate", "--noinput", "-v", "0"], environment)
    manage(["shell", "-c", "from django.contrib.auth import get_user_model; "
            f"get_user_model().objects.create_user('{TRIAL_USER}')"], environment)
    manage(["sauvegarder", "--sans-medias", "--dossier", str(folder)], environment)
    (archive,) = folder.glob("convergefood-sauvegarde-*.zip")
    with zipfile.ZipFile(archive) as content:
        content.extract("base.dump", folder)
    server.psql(f"CREATE DATABASE {RESTORED_DATABASE};")
    restored_uri = server.get_uri(database=RESTORED_DATABASE)
    subprocess.run([str(bin_path / f"pg_restore{suffix}"), "--no-owner", "--exit-on-error", "-d", restored_uri,
                    str(folder / "base.dump")], check=True, timeout=STEP_LIMIT_SECONDS)
    found = subprocess.run([str(bin_path / f"psql{suffix}"), "-At", "-d", restored_uri, "-c",
                            f"SELECT count(*) FROM auth_user WHERE username = '{TRIAL_USER}'"],
                           check=True, capture_output=True, text=True, timeout=STEP_LIMIT_SECONDS).stdout.strip()
    if found != "1":
        print(f"ÉCHEC : le compte d'essai n'est pas dans la base restaurée (trouvé : {found!r}).")
        return 1
    print("Sauvegarde PostgreSQL faite par « sauvegarder », restaurée dans une base neuve : le compte d'essai y est.")
    return 0


def main(labels: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        import pixeltable_pgserver as pgserver
        import psycopg  # noqa: F401 : le pilote dont Django a besoin
        from pixeltable_pgserver.postgres_server import POSTGRES_VERSIONS
        from pixeltable_pgserver.utils import TARGET_POSTGRES_VERSION
    except ImportError:
        print(MISSING)
        return 2
    bin_path = Path(POSTGRES_VERSIONS[TARGET_POSTGRES_VERSION])
    # Restes d'un essai coupé de force : on arrête son serveur et on repart d'un dossier neuf.
    stop_with_pg_ctl(bin_path)
    if not delete_work_folder():
        print(f"Le dossier {WORK.name}/ d'un essai précédent ne peut pas être supprimé : supprimez-le à la main.")
        return 2
    WORK.mkdir()
    keep_temporary_files_in(WORK / "tmp")
    server = pgserver.get_server(DATA, cleanup_mode="stop")
    try:
        version = server.psql("SHOW server_version;").strip().splitlines()[-2].strip()
        print(f"PostgreSQL {version} démarré dans {WORK.name}/.", flush=True)
        if BACKUP_FLAG in labels:
            return check_backup(server, bin_path)
        return run_tests(labels, server.get_uri())
    finally:
        server.cleanup()
        stop_with_pg_ctl(bin_path)  # la bibliothèque n'arrête pas toujours le serveur : on s'en assure
        if delete_work_folder():
            print("PostgreSQL arrêté, dossier d'essai supprimé.")
        else:
            print(f"PostgreSQL arrêté. Le dossier {WORK.name}/ n'a pas pu être supprimé : supprimez-le à la main.")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
