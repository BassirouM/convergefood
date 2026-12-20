#!/usr/bin/env python3
"""Mise en ligne gratuite sur PythonAnywhere (compte gratuit, sans carte bancaire).

Dans une console Bash de PythonAnywhere :

    git clone https://github.com/BassirouM/convergefood.git
    python3.13 convergefood/deploy/pythonanywhere.py

Le site s'installe en démonstration. Relancer la seconde commande le met à jour : les réglages, les secrets et les
données sont gardés. Deux options changent de mode, sans rien effacer :

    python3.13 convergefood/deploy/pythonanywhere.py --production coordination@exemple.org
    python3.13 convergefood/deploy/pythonanywhere.py --demonstration

La première met la démonstration de côté et ouvre une base neuve, avec un premier super administrateur à cette
adresse. La seconde met la production de côté et reprend la démonstration.

Pour tenir deux sites, l'un pour la démonstration et la formation, l'autre pour la production, il faut deux comptes.
Sur le compte neuf de la production, la première commande porte l'option --production : le site ouvre directement
en production, sans aucune donnée de démonstration.

Le script n'utilise que la bibliothèque standard : il tourne avant toute installation. Les secrets sont créés sur
place, propres à ce site, et ne sont jamais affichés. Guide : docs/DEPLOIEMENT_GRATUIT.md.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MIN_PYTHON = (3, 12)
VENV_NAME = "convergefood"
DEFAULT_DOMAIN = "pythonanywhere.com"
ACCOUNT_NAME = re.compile(r"[A-Za-z0-9_-]+")
HEALTH_PATH = "/sante/"
HEALTH_PAUSE = 5  # secondes entre deux essais
# Après un rechargement, PythonAnywhere laisse encore répondre l'ancien site un moment : sur un vrai compte, la page
# par défaut d'un site neuf a répondu 404 pendant 38 secondes. Le script attend donc jusqu'à trois minutes.
HEALTH_ATTEMPTS = 180 // HEALTH_PAUSE + 1
HSTS_SECONDS = 31536000  # un an : le site n'est servi qu'en HTTPS
# Réponses 409 de l'API après un rechargement qui a bien eu lieu : c'est la vérification finale qui tranche.
RELOAD_WARNINGS = frozenset({"slow_startup_error", "cname_error"})
RESTARTED = "CONVERGEFOOD_CODE_A_JOUR"  # posée quand le script se relance après avoir téléchargé du nouveau code
NETWORK_TIMEOUT = 90
ERROR_LINES = 15
BASE_STEPS = (("migrate", "--noinput"), ("charger_referentiels",))
DEMO_STEPS = (("demo_setup", "--si-vide"),)
# En dernier, avant le redémarrage : les fichiers statiques, puis l'archive du code source de la page « À propos »
# (préparée ici, le site n'a plus à la construire au premier téléchargement).
LAST_STEPS = (("collectstatic", "--noinput"), ("preparer_archive",))
# Les deux modes du site, et la valeur de DEMO_MODE dans .env. Les données du mode quitté attendent dans
# instance-<mode>, à côté de instance/ : rien n'est effacé, et le retour les reprend.
DEMONSTRATION, PRODUCTION = "demonstration", "production"
DEMO_MODE_VALUES = {DEMONSTRATION: "1", PRODUCTION: "0"}
MODE_NAMES = {DEMONSTRATION: "démonstration", PRODUCTION: "production"}  # tels qu'on les écrit à l'écran
DEMO_MODE_ON = frozenset({"1", "true", "oui", "yes", "on"})  # comme env_bool dans les réglages du projet
ADDRESS = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")
CODE_FILE = "premier-acces-convergefood.txt"
OWNER_ONLY = 0o600
USAGE = (
    "option inconnue. Trois façons de lancer ce script : sans option (installer ou mettre à jour) ; "
    "--production adresse@exemple.org (ouvrir la production, ou y revenir) ; --demonstration (revenir à la "
    "démonstration).")
NO_ADDRESS = (
    "pour ouvrir la production, donnez l'adresse de courriel complète du premier super administrateur, par exemple : "
    "--production coordination@exemple.org. Rien n'a été changé.")
NO_TOKEN = (
    "il manque le jeton de l'API de PythonAnywhere. Dans PythonAnywhere : menu « Account », onglet « API Token », "
    "bouton « Create a new API token ». Ouvrez ensuite une nouvelle console Bash et relancez cette commande.")
STALE_TOKEN = (
    "PythonAnywhere n'accepte pas le jeton de l'API de cette console (code {status}). Ouvrez une nouvelle console "
    "Bash : elle prendra le jeton à jour. Relancez ensuite cette commande.")


class Stop(Exception):
    """Arrêt propre : le message dit ce qui manque ou ce qui a échoué."""


def check_python(version=sys.version_info) -> None:
    if tuple(version[:2]) < MIN_PYTHON:
        raise Stop("il faut Python 3.12 ou plus récent. Relancez avec : python3.13 convergefood/deploy/pythonanywhere.py")


def console_environ(environ=None, user=getpass.getuser) -> dict:
    """L'environnement de la console, avec le nom du compte même quand la variable USER manque."""
    environ = os.environ if environ is None else environ
    return {**environ, "USER": environ.get("USER") or user()}


def account_name(environ) -> str:
    name = environ.get("USER", "")
    if not ACCOUNT_NAME.fullmatch(name):
        raise Stop("le nom du compte est introuvable ou inattendu (variable USER). Lancez le script dans une console "
                   "Bash de PythonAnywhere.")
    return name


def trusted(host: str) -> str:
    """Refuse une adresse qui n'est pas celle de PythonAnywhere : le jeton de l'API ne part nulle part ailleurs."""
    if host != DEFAULT_DOMAIN and not host.endswith("." + DEFAULT_DOMAIN):
        raise Stop(f"l'adresse {host} n'est pas celle de PythonAnywhere : rien n'a été fait.")
    return host


def site_domain(environ) -> str:
    return trusted(environ.get("PYTHONANYWHERE_DOMAIN", DEFAULT_DOMAIN))


def site_host(environ) -> str:
    """Le système qui porte le compte : www.pythonanywhere.com, ou eu.pythonanywhere.com en Europe."""
    domain = site_domain(environ)
    return trusted(environ.get("PYTHONANYWHERE_SITE") or (f"www.{domain}" if domain == DEFAULT_DOMAIN else domain))


def webapp_domain(username: str, environ) -> str:
    return f"{username}.{site_domain(environ)}".lower()


def venv_python(venv: Path, system: str = os.name) -> Path:
    """L'interpréteur de l'environnement Python du site. Le cas Windows ne sert qu'aux répétitions sur un poste."""
    return venv / ("Scripts/python.exe" if system == "nt" else "bin/python")


def wsgi_text(project: Path) -> str:
    return (
        '"""Fichier écrit par deploy/pythonanywhere.py : ne pas le modifier à la main."""\n'
        "import sys\n\n"
        f"PROJECT = {str(project)!r}\n"
        "if PROJECT not in sys.path:\n"
        "    sys.path.insert(0, PROJECT)\n\n"
        "from convergefood.wsgi import application  # noqa: E402, F401\n")


def readable_password() -> str:
    """Mot de passe des comptes de démonstration : facile à dicter et à taper sur un téléphone."""
    return "-".join(secrets.token_hex(2) for _ in range(3))


def env_text(domain: str) -> str:
    return (
        "# Réglages de ce site, écrits par deploy/pythonanywhere.py à la première installation.\n"
        "# Les secrets sont propres à ce site : ne pas les publier.\n"
        f"SECRET_KEY={secrets.token_hex(32)}\n"
        "DEMO_MODE=1\n"
        f"PUBLIC_URL=https://{domain}\n"
        f"SECURE_HSTS_SECONDS={HSTS_SECONDS}\n"
        f"DEMO_PASSWORD={readable_password()}\n"
        f"KOBO_MOCK_TOKEN={secrets.token_hex(24)}\n")


def ensure_env(path: Path, domain: str) -> bool:
    """Écrit les réglages à la première installation seulement, lisibles par le compte seul."""
    if path.exists():
        return False
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, OWNER_ONLY)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(env_text(domain))
    return True


def parse_arguments(argv) -> tuple[str, str]:
    """Le mode demandé (vide : rester dans le mode en place) et l'adresse du premier super administrateur."""
    if not argv:
        return "", ""
    if list(argv) == ["--demonstration"]:
        return DEMONSTRATION, ""
    if argv[0] == "--production" and len(argv) <= 2:
        address = argv[1].strip().lower() if len(argv) == 2 else ""
        if address and not ADDRESS.fullmatch(address):
            raise Stop(NO_ADDRESS)
        return PRODUCTION, address
    raise Stop(USAGE)


def current_mode(env_file: Path) -> str:
    """Le mode écrit dans les réglages du site ; sans réglage, la démonstration, comme le projet."""
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    value = values.get("DEMO_MODE", "").strip().lower()
    return DEMONSTRATION if not value or value in DEMO_MODE_ON else PRODUCTION


def set_setting(env_file: Path, key: str, value: str) -> None:
    """Change une ligne des réglages sans toucher aux autres ; le fichier reste lisible par le compte seul."""
    lines = env_file.read_text(encoding="utf-8").splitlines()
    rank = next((index for index, line in enumerate(lines) if line.startswith(f"{key}=")), len(lines))
    changed = [*lines[:rank], f"{key}={value}", *lines[rank + 1:]]
    temporary = env_file.with_name(env_file.name + ".nouveau")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(changed) + "\n")
    os.replace(temporary, env_file)


def check_switch(project: Path, target: str, address: str) -> bool:
    """Vrai s'il faut changer de mode. Arrête avant tout changement si le passage ne peut pas se faire."""
    current = current_mode(project / ".env")
    if not target or target == current:
        return False
    aside = project / f"instance-{current}"
    if aside.exists():
        raise Stop(f"le dossier {aside.name} existe déjà : il garde des données mises de côté, et rien n'a été "
                   "changé. Renommez-le, puis relancez cette commande.")
    if target == PRODUCTION and not address and not (project / f"instance-{PRODUCTION}").exists():
        raise Stop(NO_ADDRESS)
    return True


def switch_mode(project: Path, target: str) -> None:
    """Met de côté les données du mode en place et reprend celles de l'autre mode, s'il en a. Rien n'est effacé."""
    current = current_mode(project / ".env")
    active, back = project / "instance", project / f"instance-{target}"
    if active.exists():
        active.rename(project / f"instance-{current}")
    if back.exists():
        back.rename(active)
    set_setting(project / ".env", "DEMO_MODE", DEMO_MODE_VALUES[target])


def switch_line(target: str, left: str, moved: bool) -> str:
    """Ce que le script dit du changement de mode. Sur un compte neuf, il n'y a encore aucune donnée à garder."""
    if moved:
        return (f"      Passage en {MODE_NAMES[target]} : les données de la {MODE_NAMES[left]} sont gardées dans "
                f"instance-{left}, rien n'est effacé.")
    if target == PRODUCTION:
        return "      Site ouvert directement en production : aucune donnée de démonstration n'est chargée."
    return f"      Passage en {MODE_NAMES[target]}."


def run_command(command, cwd: Path) -> str:
    """Lance une commande sans rien afficher ; si elle échoue, montre la fin de ce qu'elle a écrit."""
    result = subprocess.run([str(part) for part in command], cwd=cwd, capture_output=True, text=True,
                            errors="replace")
    if result.returncode:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-ERROR_LINES:])
        raise Stop(f"la commande « {' '.join(str(part) for part in command[-3:])} » a échoué :\n{tail}")
    return result.stdout


def _decode(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8") or "null")
    except ValueError:
        return raw.decode("utf-8", "replace")[:300]


class Api:
    """L'API de PythonAnywhere pour ce compte. Le jeton vient de la variable API_TOKEN de la console."""

    def __init__(self, host: str, username: str, token: str):
        self.base = f"https://{host}/api/v0/user/{username}/"
        self.headers = {"Authorization": f"Token {token}"}

    def __call__(self, method: str, path: str, data: dict | None = None):
        body = urllib.parse.urlencode(data).encode("utf-8") if data else None
        request = urllib.request.Request(self.base + path, data=body, method=method, headers=self.headers)
        try:
            with urllib.request.urlopen(request, timeout=NETWORK_TIMEOUT) as response:
                return response.status, _decode(response.read())
        except urllib.error.HTTPError as error:
            return error.code, _decode(error.read())
        except OSError as error:
            raise Stop(f"PythonAnywhere ne répond pas ({error}). Réessayez dans une minute.") from error


def fetch_page(url: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=NETWORK_TIMEOUT) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except OSError as error:
        return 0, str(error)


def restart_script(environ, argv=()) -> int:
    """Relance le script tel qu'il vient d'être téléchargé, avec les mêmes options : c'est la nouvelle version
    qui installe."""
    os.execve(sys.executable, [sys.executable, str(Path(__file__).resolve()), *argv], {**environ, RESTARTED: "1"})
    return 0  # jamais atteint : execve remplace le processus


def expect(status: int, accepted: tuple[int, ...], action: str, answer) -> None:
    if status not in accepted:
        raise Stop(f"PythonAnywhere a refusé de {action} (code {status}) : {answer}")


def update_code(project: Path, run) -> bool:
    """Télécharge le nouveau code. Renvoie True s'il y en avait."""
    if not (project / ".git").exists():
        return False
    before = run(["git", "rev-parse", "HEAD"], project).strip()
    run(["git", "pull", "--ff-only"], project)
    return run(["git", "rev-parse", "HEAD"], project).strip() != before


def create_venv(venv: Path, project: Path, run) -> None:
    """Crée l'environnement Python du site. Si le module venv manque chez l'hébergeur, passe par virtualenv."""
    try:
        run([sys.executable, "-m", "venv", venv], project)
    except Stop:
        shutil.rmtree(venv, ignore_errors=True)
        run(["virtualenv", "--python", sys.executable, venv], project)


def install_libraries(project: Path, venv: Path, run) -> Path:
    python = venv_python(venv)
    if not python.exists():
        create_venv(venv, project, run)
    run([python, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "-q",
         "-r", "requirements.txt"], project)
    return python


def configure_webapp(api, domain: str, project: Path, venv: Path) -> bool:
    """Crée l'application web si elle n'existe pas, puis la fait pointer sur le projet. Renvoie True si créée.

    L'API écrit la version de Python de deux façons : « python313 » à la création, « 3.13 » ensuite."""
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    status, webapps = api("GET", "webapps/")
    if status in (401, 403):
        raise Stop(STALE_TOKEN.format(status=status))
    expect(status, (200,), "lire la liste des applications web", webapps)
    existing = next((webapp for webapp in webapps if webapp.get("domain_name") == domain), None)
    if existing is None:
        creation = {"domain_name": domain, "python_version": "python" + version.replace(".", "")}
        status, answer = api("POST", "webapps/", creation)
        expect(status, (200, 201), "créer l'application web", answer)
    other_python = existing is not None and existing.get("python_version") not in (None, version)
    status, answer = api("PATCH", f"webapps/{domain}/", {
        **({"python_version": version} if other_python else {}),
        "source_directory": str(project), "virtualenv_path": str(venv), "force_https": "true"})
    expect(status, (200,), "régler l'application web", answer)
    return existing is None


def reload_webapp(api, domain: str, out) -> None:
    status, answer = api("POST", f"webapps/{domain}/reload/")
    if status == 409 and isinstance(answer, dict) and answer.get("error") in RELOAD_WARNINGS:
        out("      PythonAnywhere n'a pas pu confirmer le démarrage du site : la vérification qui suit le dira.")
        return
    expect(status, (200,), "recharger l'application web", answer)


def is_healthy(status: int, text: str) -> bool:
    try:
        return status == 200 and json.loads(text).get("etat") == "ok"
    except (ValueError, AttributeError):
        return False


def check_health(domain: str, fetch, pause) -> None:
    """Attend que le site réponde : juste après un rechargement, les premiers essais peuvent échouer."""
    status = 0
    for attempt in range(HEALTH_ATTEMPTS):
        if attempt:
            pause(HEALTH_PAUSE)
        status, text = fetch(f"https://{domain}{HEALTH_PATH}")
        if is_healthy(status, text):
            return
    raise Stop(f"le site https://{domain} ne répond pas correctement (code {status}). Dans PythonAnywhere, "
               "onglet « Web », ouvrez le fichier « error log » : sa dernière erreur dit ce qui manque.")


def closing_lines(mode: str, domain: str, project: Path, python: Path, code_file: Path | None) -> list[str]:
    """Ce que le script dit à la fin : l'adresse, puis ce qu'il reste à faire dans ce mode."""
    script = project / "deploy" / "pythonanywhere.py"
    renew = "À retenir : une fois par mois, onglet « Web », bouton « Run until … from today » : il prolonge le site."
    if mode == DEMONSTRATION:
        return ["", f"C'est en ligne : https://{domain}",
                "Comptes de démonstration : docs/COMPTES_DE_TEST.md. Leur mot de passe est propre à ce site :",
                f"    grep DEMO_PASSWORD {project / '.env'}", renew,
                f"Pour mettre à jour : python3.13 {script}"]
    first_access = [] if code_file is None else [
        "Premier accès du super administrateur : son code est dans un fichier que ce compte seul peut lire :",
        f"    cat {code_file}",
        "Sur le site : « Entrer un code », son adresse, le code, puis le mot de passe choisi. Supprimez ensuite le "
        "fichier."]
    aside = project / f"instance-{DEMONSTRATION}"
    way_back = [] if not aside.exists() else [
        f"La démonstration est gardée dans {aside}. Pour y revenir :",
        f"    python3.13 {script} --demonstration"]
    return ["", f"C'est en ligne, en production : https://{domain}", *first_access,
            "Contrôle avant d'ouvrir aux utilisateurs :",
            f"    cd {project} && {python} manage.py verifier_production", *way_back, renew,
            f"Pour mettre à jour : python3.13 {script}"]


def install(environ, *, project: Path, home: Path, run, api, fetch, wsgi_dir: Path, out, restart, pause,
            argv=()) -> int:
    check_python()
    target, address = parse_arguments(list(argv))
    username = account_name(environ)
    domain, host = webapp_domain(username, environ), site_host(environ)
    if api is None:
        if not environ.get("API_TOKEN"):
            raise Stop(NO_TOKEN)
        api = Api(host, username, environ["API_TOKEN"])
    if not (project / "manage.py").exists():
        raise Stop(f"le projet est introuvable dans {project}.")
    venv = home / ".virtualenvs" / VENV_NAME

    switching = check_switch(project, target, address)

    out("[1/6] Code à jour")
    if update_code(project, run) and environ.get(RESTARTED) != "1":
        out("      Nouveau code téléchargé : le script se relance.")
        return restart(environ, list(argv))
    out("[2/6] Bibliothèques Python (une à deux minutes la première fois)")
    python = install_libraries(project, venv, run)
    out("[3/6] Réglages du site")
    created = ensure_env(project / ".env", domain)
    out("      Réglages créés, avec des secrets propres à ce site." if created else "      Réglages gardés.")
    if switching:
        left, moved = current_mode(project / ".env"), (project / "instance").exists()
        switch_mode(project, target)
        out(switch_line(target, left, moved))
    mode = current_mode(project / ".env")
    code_file = home / CODE_FILE if mode == PRODUCTION and address else None
    if mode == DEMONSTRATION:
        out("[4/6] Base de données, données de démonstration, fichiers statiques")
    else:
        out("[4/6] Base de données, listes de référence, fichiers statiques")
    for step in (*BASE_STEPS, *(DEMO_STEPS if mode == DEMONSTRATION else ())):
        run([python, "manage.py", *step], project)
    if code_file is not None:
        run([python, "manage.py", "ouvrir_production", "--identifiant", address, "--fichier-code", code_file], project)
    for step in LAST_STEPS:
        run([python, "manage.py", *step], project)
    out("[5/6] Application web")
    configure_webapp(api, domain, project, venv)
    (wsgi_dir / f"{domain.replace('.', '_')}_wsgi.py").write_text(wsgi_text(project), encoding="utf-8", newline="\n")
    reload_webapp(api, domain, out)
    out("[6/6] Vérification (le site peut mettre jusqu'à trois minutes à redémarrer)")
    check_health(domain, fetch, pause)
    for line in closing_lines(mode, domain, project, python, code_file):
        out(line)
    return 0


def main(environ=None, *, project: Path | None = None, home: Path | None = None, run=run_command, api=None,
         fetch=fetch_page, wsgi_dir: Path = Path("/var/www"), out=print, restart=restart_script,
         pause=time.sleep, argv=None) -> int:
    environ = console_environ() if environ is None else environ
    project = Path(__file__).resolve().parent.parent if project is None else project
    home = Path.home() if home is None else home
    try:
        return install(environ, project=project, home=home, run=run, api=api, fetch=fetch, wsgi_dir=wsgi_dir,
                       out=out, restart=restart, pause=pause, argv=sys.argv[1:] if argv is None else argv)
    except Stop as stop:
        out(f"ARRÊT : {stop}")
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
