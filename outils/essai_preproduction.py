"""Pré-production locale : l'application comme en production, pour la recette avant la mise en service.

Une copie neuve du code (le dernier état, sans .venv ni données), ses bibliothèques installées depuis
requirements.lock.txt comme sur le serveur, une base PostgreSQL vide, les réglages de production (DEBUG=0,
DEMO_MODE=0 : vraie date, ni connexion rapide ni réinitialisation) et le serveur waitress. Deux différences
seulement avec la production : les courriels sont écrits dans des fichiers, et Kobo est le serveur simulé.

    .venv\\Scripts\\python.exe outils\\essai_preproduction.py            démarre ; Ctrl+C arrête tout
    .venv\\Scripts\\python.exe outils\\essai_preproduction.py --garder   garde le dossier à l'arrêt (journaux, courriels)
    .venv\\Scripts\\python.exe outils\\essai_preproduction.py --arreter  arrête une pré-production lancée ailleurs

Adresse : http://127.0.0.1:8010/. Le premier compte est créé comme en production (createsuperuser) ; son
identifiant et son mot de passe sont dans _essai_preprod/premier_compte.txt. Tout va dans _essai_preprod/
(ignoré par git). À l'arrêt, le serveur et PostgreSQL sont arrêtés, même après une erreur.
"""
from __future__ import annotations

import io
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from outils import essai_postgresql as pg  # noqa: E402

WORK = ROOT / "_essai_preprod"
APP = WORK / "app"
DATA = WORK / "pg"
STOP_FILE = WORK / "arreter"
RUNNING_FILE = WORK / "en_cours"
ACCOUNT_FILE = WORK / "premier_compte.txt"
PORT = 8010
ADDRESS = f"http://127.0.0.1:{PORT}/"
FIRST_ACCOUNT = "admin.recette"
DATABASE = "convergefood"
READY_LIMIT_SECONDS = 90
STOP_LIMIT_SECONDS = 120
STEP_LIMIT_SECONDS = 15 * 60
# Réglages de production, sauf deux : courriels écrits dans des fichiers, Kobo simulé. La ligne DEMO_TODAY du
# modèle de .env reste en place : en production, elle ne doit rien changer (vraie date du jour).
PRODUCTION = {"DEBUG": "0", "DEMO_MODE": "0", "DEMO_QUICK_LOGIN": "0", "PUBLIC_MODE": "0", "KOBO_MODE": "mock",
              "EMAIL_BACKEND": "digest.mail.FileEmailBackend", "SITE_URL": ADDRESS.rstrip("/")}
HTTPS_CHECK = {"PUBLIC_URL": "https://convergefood.exemple.org", "SECURE_HSTS_SECONDS": "2592000"}


def run(args: list[str], step: str, env: dict | None = None) -> subprocess.CompletedProcess:
    started = time.monotonic()
    result = subprocess.run(args, cwd=APP, env=env, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=STEP_LIMIT_SECONDS, check=False)
    print(f"{step} : code {result.returncode} ({time.monotonic() - started:.0f} s)", flush=True)
    if result.returncode != 0:
        print((result.stdout + result.stderr)[-3000:], flush=True)
        raise RuntimeError(f"étape en échec : {step}")
    return result


def copy_code() -> None:
    """Le dernier état du code, modifications en cours comprises (sans les fichiers que git ne suit pas)."""
    snapshot = subprocess.run(["git", "stash", "create"], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip() or "HEAD"
    archive = subprocess.run(["git", "archive", "--format=zip", snapshot], cwd=ROOT, capture_output=True,
                             check=True).stdout
    with zipfile.ZipFile(io.BytesIO(archive)) as zipped:
        zipped.extractall(APP)
    # Fichiers nouveaux pas encore suivis par git (hors fichiers ignorés) : ils font partie du code à essayer.
    new_files = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=ROOT,
                               capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    for name in filter(None, new_files):
        target = APP / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)
    print(f"copie du code : {len(list(APP.rglob('*')))} fichiers ({'modifications en cours comprises' if snapshot != 'HEAD' else 'dernier commit'})")


def python() -> str:
    return str(APP / ".venv" / "Scripts" / "python.exe")


def write_settings(database_url: str) -> dict:
    """Le .env de production, tiré du modèle livré ; renvoie l'environnement des commandes (sans réglage hérité)."""
    values = {**PRODUCTION, "DATABASE_URL": database_url}
    lines = (APP / ".env.exemple").read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if line.split("=", 1)[0].strip() not in values]
    (APP / ".env").write_text("\n".join(kept + [f"{key}={value}" for key, value in values.items()]) + "\n",
                              encoding="utf-8")
    names = {line.split("=", 1)[0].strip() for line in lines if "=" in line and not line.startswith("#")}
    return {key: value for key, value in os.environ.items() if key not in names | set(values)}


def prepare(server) -> dict:
    copy_code()
    run([sys.executable, "-m", "venv", str(APP / ".venv")], "1. environnement .venv")
    run([python(), "-m", "pip", "install", "-q", "-r", "requirements.lock.txt"], "2. bibliothèques (requirements.lock.txt)")
    server.psql(f"CREATE DATABASE {DATABASE};")
    env = write_settings(server.get_uri(database=DATABASE))
    run([python(), "manage.py", "migrate", "--noinput"], "3. base PostgreSQL vide (migrate)", env)
    run([python(), "manage.py", "charger_referentiels"], "4. listes de référence (charger_referentiels)", env)
    run([python(), "manage.py", "collectstatic", "--noinput"], "5. fichiers statiques (collectstatic)", env)
    password = secrets.token_urlsafe(12)
    run([python(), "manage.py", "createsuperuser", "--noinput"], "6. premier compte (createsuperuser)",
        {**env, "DJANGO_SUPERUSER_USERNAME": FIRST_ACCOUNT, "DJANGO_SUPERUSER_EMAIL": f"{FIRST_ACCOUNT}@example.org",
         "DJANGO_SUPERUSER_PASSWORD": password})
    ACCOUNT_FILE.write_text(f"Adresse : {ADDRESS}\nIdentifiant : {FIRST_ACCOUNT}\nMot de passe : {password}\n",
                            encoding="utf-8")
    run([python(), "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        "7. contrôle de déploiement de Django, réglages HTTPS (check --deploy)", {**env, **HTTPS_CHECK})
    return env


def serve(env: dict) -> subprocess.Popen:
    log = open(WORK / "serveur.log", "w", encoding="utf-8")  # noqa: SIM115 : ouvert tant que le serveur tourne
    process = subprocess.Popen([python(), "-m", "waitress", f"--listen=127.0.0.1:{PORT}", "convergefood.wsgi:application"],
                               cwd=APP, env=env, stdout=log, stderr=subprocess.STDOUT)
    process.log_file = log  # fermé à l'arrêt : sous Windows, un fichier ouvert ne se supprime pas
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # adresse locale : jamais de relais
    deadline = time.monotonic() + READY_LIMIT_SECONDS
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with opener.open(ADDRESS + "sante/", timeout=5) as response:
                if response.status == 200:
                    return process
        except OSError:
            time.sleep(1)
    raise RuntimeError("le serveur ne répond pas : voir _essai_preprod/serveur.log")


def stop_tree(process: subprocess.Popen) -> None:
    """Sous Windows, le python.exe de .venv lance un second processus : on arrête les deux."""
    if process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
        process.wait(timeout=30)
    process.log_file.close()


def ask_to_stop() -> int:
    if not RUNNING_FILE.exists():
        print("Aucune pré-production en cours.")
        return 0
    STOP_FILE.touch()
    deadline = time.monotonic() + STOP_LIMIT_SECONDS
    while RUNNING_FILE.exists() and time.monotonic() < deadline:
        time.sleep(1)
    print("Pré-production arrêtée." if not RUNNING_FILE.exists() else "La pré-production ne s'arrête pas : voir son terminal.")
    return 0 if not RUNNING_FILE.exists() else 1


def main(args: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--arreter" in args:
        return ask_to_stop()
    try:
        import pixeltable_pgserver as pgserver
        from pixeltable_pgserver.postgres_server import POSTGRES_VERSIONS
        from pixeltable_pgserver.utils import TARGET_POSTGRES_VERSION
    except ImportError:
        print(pg.MISSING)
        return 2
    bin_path = Path(POSTGRES_VERSIONS[TARGET_POSTGRES_VERSION])
    pg.stop_with_pg_ctl(bin_path, DATA)  # restes d'une pré-production coupée de force
    if not pg.delete_work_folder(WORK):
        print(f"Le dossier {WORK.name}/ ne peut pas être supprimé : supprimez-le à la main.")
        return 2
    WORK.mkdir()
    pg.keep_temporary_files_in(WORK / "tmp")
    server = pgserver.get_server(DATA, cleanup_mode="stop")
    process = None
    code = 0
    try:
        env = prepare(server)
        process = serve(env)
        RUNNING_FILE.touch()
        print(f"Pré-production prête : {ADDRESS} (premier compte : {ACCOUNT_FILE.relative_to(ROOT)})", flush=True)
        while not STOP_FILE.exists() and process.poll() is None:
            time.sleep(1)
        if process.poll() is not None:
            print("Le serveur s'est arrêté seul : voir _essai_preprod/serveur.log")
            code = 1
    except KeyboardInterrupt:
        pass
    except RuntimeError as error:
        print(f"Pré-production impossible : {error}")
        code = 1
    finally:
        if process is not None:
            stop_tree(process)
        server.cleanup()
        pg.stop_with_pg_ctl(bin_path, DATA)  # la bibliothèque n'arrête pas toujours le serveur : on s'en assure
        RUNNING_FILE.unlink(missing_ok=True)
        if "--garder" in args:
            print(f"Serveur et PostgreSQL arrêtés ; dossier {WORK.name}/ gardé.")
        elif pg.delete_work_folder(WORK):
            print("Serveur et PostgreSQL arrêtés, dossier de pré-production supprimé.")
        else:
            print(f"Serveur et PostgreSQL arrêtés. Le dossier {WORK.name}/ n'a pas pu être supprimé.")
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
