"""Range la clé d'API du compte Kobo de test, sans jamais l'afficher : python manage.py enregistrer_cle_kobo.

La clé va dans instance/kobo-essai.env. Ce fichier n'est ni publié ni lu par l'application en marche : la
démonstration de cet ordinateur ne change pas. Seuls les essais sur le vrai serveur le lisent."""
import os
import re
from getpass import getpass
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

# Serveur mondial de KoboToolbox : compte gratuit, et joignable depuis l'hébergement gratuit du site.
SERVER = "https://kf.kobotoolbox.org"
KEY_SHAPE = re.compile(r"[0-9a-f]{40}")
TIMEOUT = 30  # secondes
# La clé n'est lisible que par le compte qui l'a rangée (sans effet sous Windows, où le dossier du compte protège).
OWNER_ONLY_FILE = 0o600
OWNER_ONLY_FOLDER = 0o700
PROMPT = "Collez la clé d'API Kobo, puis appuyez sur Entrée (rien ne s'affiche pendant le collage, c'est normal) : "
NOT_A_KEY = ("Ce texte n'est pas une clé d'API Kobo : elle fait 40 caractères, des chiffres et des lettres de a à f. "
             "Rien n'a été enregistré.")
REFUSED = ("Clé refusée par Kobo : recopiez-la depuis « Paramètres du compte », onglet « Sécurité ». "
           "Rien n'a été enregistré.")


def clean_key(typed: str) -> str:
    key = typed.strip().removeprefix("Token").strip().lower()
    if not KEY_SHAPE.fullmatch(key):
        raise CommandError(NOT_A_KEY)
    return key


def accepted(server: str, key: str) -> bool | None:
    """True : Kobo accepte la clé. False : il la refuse. None : il ne répond pas, le contrôle reste à faire."""
    try:
        answer = requests.get(f"{server}/api/v2/assets/", params={"format": "json", "limit": 1},
                              headers={"Authorization": f"Token {key}"}, timeout=TIMEOUT)
    except requests.RequestException:
        return None
    if answer.status_code in (401, 403):
        return False
    return True if answer.status_code == 200 else None


def save(path: Path, values: dict[str, str]) -> None:
    """Écrit ces réglages dans le fichier ; les autres lignes (identifiants des formulaires) sont gardées."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kept = [line for line in lines if line.split("=", 1)[0] not in values]
    text = "\n".join([*kept, *(f"{name}={value}" for name, value in values.items())]) + "\n"
    path.parent.mkdir(mode=OWNER_ONLY_FOLDER, parents=True, exist_ok=True)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY_FILE)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    os.chmod(path, OWNER_ONLY_FILE)  # un fichier déjà là peut avoir des droits plus larges


class Command(BaseCommand):
    help = "Range la clé d'API du compte Kobo de test dans instance/kobo-essai.env, sans l'afficher."

    def add_arguments(self, parser):
        parser.add_argument("--fichier", default=str(settings.INSTANCE_DIR / "kobo-essai.env"),
                            help="Fichier où ranger la clé (par défaut : instance/kobo-essai.env).")
        parser.add_argument("--serveur", default=SERVER, help=f"Serveur KoboToolbox (par défaut : {SERVER}).")

    def handle(self, *args, **options):
        server = options["serveur"].rstrip("/")
        key = clean_key(getpass(PROMPT))
        state = accepted(server, key)
        if state is False:
            raise CommandError(REFUSED)
        save(Path(options["fichier"]), {"KOBO_MODE": "live", "KOBO_API": "kobotoolbox", "KOBO_URL": server,
                                        "KOBO_TOKEN": key})
        if state:
            self.stdout.write(self.style.SUCCESS(f"Clé acceptée par Kobo ({server}) et enregistrée. "
                                                 "Elle n'a pas été affichée."))
        else:
            self.stdout.write("Kobo ne répond pas pour l'instant : la clé est enregistrée, elle sera contrôlée au "
                              "premier essai.")
