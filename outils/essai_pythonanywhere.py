"""Répétition de l'installation gratuite (deploy/pythonanywhere.py), sans compte PythonAnywhere.

Les commandes sont vraies : environnement Python neuf, bibliothèques, base, données fictives, fichiers statiques.
Seule l'API de PythonAnywhere est remplacée, par une fausse qui refuse ce que la vraie refuse (format de la version
de Python). Le site est ensuite chargé par son fichier de démarrage, comme le fera
PythonAnywhere, et l'on contrôle : la page de santé et la page de connexion en HTTPS, le mot de passe propre au site,
le refus du mot de passe publié, puis une mise à jour qui garde les réglages et les données.

    python outils/essai_pythonanywhere.py

Tout se passe dans _essai_installation/pythonanywhere/, supprimé à la fin. Code de sortie 0 si tout est bon.
"""
from __future__ import annotations

import importlib.util
import json
import re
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


def rehearse(deploy) -> list[str]:
    """Installe, contrôle, met à jour, contrôle encore. Renvoie la liste des contrôles manqués."""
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

    def install() -> int:
        return deploy.main(ENVIRON, project=project, home=home, api=api, fetch=fetch, wsgi_dir=www,
                           pause=lambda seconds: None)

    missed = []
    if install() != 0:
        return ["la première installation s'est arrêtée"]
    settings_before = (project / ".env").read_bytes()
    first = probe(python, start, domain, project)
    print("Après l'installation :", first)
    expected = {"sante": 200, "etat": "ok", "connexion": 200, "mot_de_passe_du_site": True, "mot_de_passe_publie": False}
    missed += [f"{key} : {first.get(key)!r} au lieu de {value!r}" for key, value in expected.items()
               if first.get(key) != value]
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
        missed = rehearse(load_script())
    finally:
        clean_up()
    for line in missed:
        print("MANQUÉ :", line)
    print("RÉPÉTITION RÉUSSIE" if not missed else f"RÉPÉTITION MANQUÉE : {len(missed)} contrôle(s)")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
