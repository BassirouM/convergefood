"""Répétition de l'installation gratuite (deploy/pythonanywhere.py), sans compte PythonAnywhere.

Les commandes sont vraies : environnement Python neuf, bibliothèques, base, données fictives, fichiers statiques.
Seule l'API de PythonAnywhere est remplacée, par une fausse qui refuse ce que la vraie refuse (format de la version
de Python). Le site est ensuite chargé par son fichier de démarrage, comme le fera
PythonAnywhere, et l'on contrôle : la page de santé et la page de connexion en HTTPS, le mot de passe propre au site,
le refus du mot de passe publié, puis une mise à jour qui garde les réglages et les données. Vient ensuite le
passage en production : base neuve, premier super administrateur qui entre avec son code, contrôle de production
sans point bloquant ; puis le retour à la démonstration, intacte ; puis le retour à la production, intacte elle aussi.
Enfin un second compte, neuf, sur le système européen : il ouvre directement en production, sans aucune donnée de
démonstration, puis se met à jour. C'est la façon de tenir deux sites, l'un pour la formation, l'autre pour la production.

    python outils/essai_pythonanywhere.py

Tout se passe dans _essai_installation/pythonanywhere/, supprimé à la fin. Code de sortie 0 si tout est bon.
"""
from __future__ import annotations

import importlib.util
import json
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
WORK = BASE / "_essai_installation" / "pythonanywhere"
ENVIRON = {"USER": "essai", "API_TOKEN": "sans-objet"}
# Lancé avec le Python du site : charge le fichier de démarrage, puis interroge l'application sans passer par le réseau.
PROBE = r"""
import json, runpy, sys
from pathlib import Path

start, domain, project = sys.argv[1:4]
runpy.run_path(start)
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.test import Client

lines = Path(project, ".env").read_text(encoding="utf-8").splitlines()
values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
client = Client()
health = client.get("/sante/", secure=True, headers={"host": domain})
login = client.get(settings.LOGIN_URL, secure=True, headers={"host": domain})
print(json.dumps({
    "sante": health.status_code,
    "etat": health.json().get("etat") if health.status_code == 200 else "",
    "connexion": login.status_code,
    "comptes": get_user_model().objects.count(),
    "mot_de_passe_du_site": authenticate(username="admin", password=values["DEMO_PASSWORD"]) is not None,
    "mot_de_passe_publie": authenticate(username="admin", password=settings.DEFAULT_DEMO_PASSWORD) is not None,
}))
"""


ADDRESS = "coordination@exemple.org"
# Le second compte de la répétition : neuf, sur le système européen de PythonAnywhere.
PRODUCTION_ENVIRON = {"USER": "essaiproduction", "API_TOKEN": "sans-objet",
                      "PYTHONANYWHERE_DOMAIN": "eu.pythonanywhere.com", "PYTHONANYWHERE_SITE": "eu.pythonanywhere.com"}
# Ce qu'un site en production doit répondre une fois que son premier super administrateur a choisi son mot de passe.
IN_PRODUCTION = {"sante": 200, "etat": "ok", "connexion": 200, "mode_demonstration": False, "connexion_rapide": 404,
                 "comptes": 1, "super_administrateurs": 1, "cooperatives": 0, "mot_de_passe": True,
                 "points_a_faire": []}
FIRST_ACCESS = {"premier_acces": 302, "accueil_apres_le_code": 200}
# Le même contrôle pour la production. Avec un fichier de code : le premier super administrateur choisit son mot de
# passe par la page « Entrer un code ». Sans fichier : son mot de passe doit encore ouvrir sa session.
PROBE_PRODUCTION = r"""
import json, re, runpy, sys
from pathlib import Path

start, domain, address, password, code_file = sys.argv[1:6]
runpy.run_path(start)
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.test import Client

from core import production

client = Client()
host = {"host": domain}
health = client.get("/sante/", secure=True, headers=host)
login = client.get(settings.LOGIN_URL, secure=True, headers=host)
report = {
    "sante": health.status_code,
    "etat": health.json().get("etat") if health.status_code == 200 else "",
    "connexion": login.status_code,
    "mode_demonstration": settings.DEMO_MODE,
    "connexion_rapide": client.post("/demo/connexion-rapide/admin/", secure=True, headers=host).status_code,
    "comptes": get_user_model().objects.count(),
    "super_administrateurs": get_user_model().objects.filter(is_superuser=True, is_active=True).count(),
    "cooperatives": __import__("plans.models", fromlist=["Cooperative"]).Cooperative.objects.count(),
}
if code_file:
    code = "".join(re.search(r"(\d{3}) (\d{3})", Path(code_file).read_text(encoding="utf-8")).groups())
    first = client.post("/code/", {"username": address, "code": code, "password1": password, "password2": password},
                        secure=True, headers=host)
    report["premier_acces"] = first.status_code
    report["accueil_apres_le_code"] = client.get("/", secure=True, headers=host, follow=True).status_code
report["mot_de_passe"] = authenticate(username=address, password=password) is not None
report["points_a_faire"] = sorted(check.key for check in production.run_checks() if check.status == production.TODO)
print(json.dumps(report))
"""


class FakeApi:
    """Fausse API de PythonAnywhere : garde les applications web créées et note chaque appel.

    Comme la vraie (vue le 19 décembre 2026), elle attend « python313 » à la création et « 3.13 » au réglage."""

    def __init__(self):
        self.webapps: list[dict] = []
        self.calls: list[tuple] = []

    def __call__(self, method: str, path: str, data: dict | None = None):
        data = data or {}
        self.calls.append((method, path))
        if (method, path) == ("GET", "webapps/"):
            return 200, list(self.webapps)
        if (method, path) == ("POST", "webapps/"):
            version = re.fullmatch(r"python3(\d+)", data.get("python_version", ""))
            if not version:
                return 400, {"python_version": [f'"{data.get("python_version")}" is not a valid choice.']}
            self.webapps.append({"domain_name": data["domain_name"], "python_version": f"3.{version[1]}"})
            return 201, self.webapps[-1]
        if method == "PATCH" and not re.fullmatch(r"3\.\d+", data.get("python_version", "3.0")):
            return 400, {"python_version": [f'"{data["python_version"]}" is not a valid choice.']}
        return 200, {"status": "OK"}


def load_script():
    spec = importlib.util.spec_from_file_location("pythonanywhere_deploy", BASE / "deploy" / "pythonanywhere.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_project(target: Path) -> int:
    """Copie les fichiers suivis par git, tels qu'ils sont sur le disque : ni base, ni réglages, ni environnement."""
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=BASE, capture_output=True, check=True).stdout
    names = [name for name in listing.decode("utf-8").split("\0") if name and (BASE / name).is_file()]
    for name in names:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / name, target / name)
    return len(names)


def probe(python: Path, start: Path, domain: str, project: Path) -> dict:
    result = subprocess.run([str(python), "-c", PROBE, str(start), domain, str(project)], cwd=WORK,
                            capture_output=True, text=True)
    if result.returncode:
        return {"erreur": "\n".join(result.stderr.strip().splitlines()[-12:])}
    return json.loads(result.stdout.strip().splitlines()[-1])


def probe_production(python: Path, start: Path, domain: str, password: str, code_file: Path | None) -> dict:
    result = subprocess.run([str(python), "-c", PROBE_PRODUCTION, str(start), domain, ADDRESS, password,
                             str(code_file or "")], cwd=WORK, capture_output=True, text=True)
    if result.returncode:
        return {"erreur": "\n".join(result.stderr.strip().splitlines()[-12:])}
    return json.loads(result.stdout.strip().splitlines()[-1])


def differences(report: dict, expected: dict) -> list[str]:
    return [f"{key} : {report.get(key)!r} au lieu de {value!r}" for key, value in expected.items()
            if report.get(key) != value]


def rehearse_modes(install, demo_probe, production_probe, project: Path, home: Path, demonstration: dict) -> list[str]:
    """Production, retour à la démonstration, retour à la production : rien ne doit se perdre en route."""
    password = secrets.token_urlsafe(12)
    code_file = home / "premier-acces-convergefood.txt"

    if install(["--production", ADDRESS]) != 0:
        return ["le passage en production s'est arrêté"]
    opened = production_probe(password, code_file)
    print("En production :", opened)
    missed = differences(opened, {**IN_PRODUCTION, **FIRST_ACCESS})
    if not (project / "instance-demonstration" / "db.sqlite3").exists():
        missed.append("la base de démonstration n'a pas été gardée de côté")

    if install(["--demonstration"]) != 0:
        return [*missed, "le retour à la démonstration s'est arrêté"]
    back = demo_probe()
    print("De retour en démonstration :", back)
    if back != demonstration:
        missed.append("la démonstration n'est pas revenue comme elle était")
    if not (project / "instance-production" / "db.sqlite3").exists():
        missed.append("la base de production n'a pas été gardée de côté")

    if install(["--production"]) != 0:
        return [*missed, "le retour à la production s'est arrêté"]
    again = production_probe(password, None)
    print("De retour en production :", again)
    return [*missed, *differences(again, IN_PRODUCTION)]


def rehearse_new_production_site(deploy) -> list[str]:
    """Un second compte, neuf : il ouvre directement en production, puis se met à jour sans rien changer."""
    home, www = WORK / "home_production", WORK / "var_www_production"
    project = home / "convergefood"
    www.mkdir(parents=True)
    print(f"Second site, ouvert directement en production : {copy_project(project)} fichiers.")
    domain = deploy.webapp_domain(PRODUCTION_ENVIRON["USER"], PRODUCTION_ENVIRON)
    python = deploy.venv_python(home / ".virtualenvs" / deploy.VENV_NAME)
    start = www / f"{domain.replace('.', '_')}_wsgi.py"
    api, password = FakeApi(), secrets.token_urlsafe(12)

    def fetch(url: str) -> tuple[int, str]:
        report = probe(python, start, domain, project)
        return report.get("sante", 0), json.dumps({"etat": report.get("etat", ""), "detail": report.get("erreur", "")})

    def install(argv=()) -> int:
        return deploy.main(PRODUCTION_ENVIRON, project=project, home=home, api=api, fetch=fetch, wsgi_dir=www,
                           pause=lambda seconds: None, argv=list(argv))

    if install(["--production", ADDRESS]) != 0:
        return ["l'installation directe en production s'est arrêtée"]
    opened = probe_production(python, start, domain, password, home / "premier-acces-convergefood.txt")
    print(f"Second site ({domain}), en production :", opened)
    missed = differences(opened, {**IN_PRODUCTION, **FIRST_ACCESS})
    if (project / "instance-demonstration").exists():
        missed.append("le second site a mis une démonstration de côté alors qu'il n'en a jamais eu")
    settings_before = (project / ".env").read_bytes()

    if install() != 0:
        return [*missed, "la mise à jour du second site s'est arrêtée"]
    updated = probe_production(python, start, domain, password, None)
    print("Second site, après la mise à jour :", updated)
    missed += differences(updated, IN_PRODUCTION)
    if (project / ".env").read_bytes() != settings_before:
        missed.append("la mise à jour du second site a changé ses réglages")
    if api.calls.count(("POST", "webapps/")) != 1:
        missed.append("l'application web du second site n'a pas été créée une seule fois")
    return missed


def rehearse(deploy) -> list[str]:
    """Installe, contrôle, met à jour, contrôle encore, puis change de mode. Renvoie la liste des contrôles manqués."""
    home, www = WORK / "home", WORK / "var_www"
    project = home / "convergefood"
    www.mkdir(parents=True)
    print(f"Copie du projet : {copy_project(project)} fichiers.")
    domain = deploy.webapp_domain(ENVIRON["USER"], ENVIRON)
    python = deploy.venv_python(home / ".virtualenvs" / deploy.VENV_NAME)
    start = www / f"{domain.replace('.', '_')}_wsgi.py"
    api = FakeApi()

    def fetch(url: str) -> tuple[int, str]:
        report = probe(python, start, domain, project)
        return report.get("sante", 0), json.dumps({"etat": report.get("etat", ""), "detail": report.get("erreur", "")})

    def install(argv=()) -> int:
        return deploy.main(ENVIRON, project=project, home=home, api=api, fetch=fetch, wsgi_dir=www,
                           pause=lambda seconds: None, argv=list(argv))

    missed = []
    if install() != 0:
        return ["la première installation s'est arrêtée"]
    settings_before = (project / ".env").read_bytes()
    first = probe(python, start, domain, project)
    print("Après l'installation :", first)
    expected = {"sante": 200, "etat": "ok", "connexion": 200, "mot_de_passe_du_site": True, "mot_de_passe_publie": False}
    missed += differences(first, expected)
    if not first.get("comptes"):
        missed.append("aucun compte de démonstration")

    if install() != 0:
        return [*missed, "la mise à jour s'est arrêtée"]
    second = probe(python, start, domain, project)
    print("Après la mise à jour :", second)
    if (project / ".env").read_bytes() != settings_before:
        missed.append("la mise à jour a changé les réglages")
    if second != first:
        missed.append("la mise à jour a changé ce que le site répond")
    missed += rehearse_modes(
        install, lambda: probe(python, start, domain, project),
        lambda password, code_file: probe_production(python, start, domain, password, code_file),
        project, home, second)
    if api.calls.count(("POST", "webapps/")) != 1:
        missed.append("l'application web n'a pas été créée une seule fois")
    return missed


def clean_up() -> None:
    """Supprime le dossier de la répétition, et son dossier parent s'il ne sert à rien d'autre."""
    shutil.rmtree(WORK, ignore_errors=True)
    try:
        WORK.parent.rmdir()
    except OSError:
        pass  # absent, ou occupé par un autre essai d'installation : on le laisse


def main() -> int:
    clean_up()
    try:
        deploy = load_script()
        missed = [*rehearse(deploy), *rehearse_new_production_site(deploy)]
    finally:
        clean_up()
    for line in missed:
        print("MANQUÉ :", line)
    print("RÉPÉTITION RÉUSSIE" if not missed else f"RÉPÉTITION MANQUÉE : {len(missed)} contrôle(s)")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
