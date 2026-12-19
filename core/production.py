"""Contrôle avant d'ouvrir aux utilisateurs (`python manage.py verifier_production`).

Chaque point donne OK, À FAIRE (bloquant) ou ATTENTION (à surveiller), avec ce qu'il faut faire."""
import os
import time
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core import checks
from django.db import DEFAULT_DB_ALIAS, connection, connections
from django.db.migrations.executor import MigrationExecutor

from core.accounts import all_demo_usernames
from core.backup import PREFIX

OK, TODO, WARN = "OK", "À FAIRE", "ATTENTION"
NBSP = "\u00a0"
BACKUP_MAX_AGE_HOURS = 26  # une sauvegarde chaque nuit, avec une marge
SECRET_MIN_LENGTH = 50
KOBO_SETTINGS = ("KOBO_TOKEN", "KOBO_ASSET_UID", "KOBO_ASSET_UID_STOCK", "KOBO_ASSET_UID_PRIX", "KOBO_ASSET_UID_SBCC")
LOCAL_HOSTS = ("", "localhost", "127.0.0.1")
SAMPLE_SENDERS = ("example.org", "exemple.org")  # adresses des modèles de réglages


@dataclass(frozen=True)
class Check:
    key: str
    status: str
    text: str
    advice: str = ""


def counted(number: int, one: str, many: str) -> str:
    return f"1 {one}" if number == 1 else f"{number} {many}"


def check_debug() -> Check:
    if settings.DEBUG:
        return Check("debug", TODO, "Le mode de débogage est allumé.", "écrire DEBUG=0 dans .env.")
    return Check("debug", OK, "Le mode de débogage est coupé.")


def check_demo() -> Check:
    if settings.DEMO_MODE:
        return Check("demo", TODO, "Le mode démonstration est allumé (date simulée, connexion rapide, réinitialisation).",
                     "écrire DEMO_MODE=0 dans .env.")
    return Check("demo", OK, "Le mode démonstration est coupé.")


def check_public_mode() -> Check:
    if settings.PUBLIC_MODE:
        return Check("public_mode", TODO, "Le mode « lien temporaire » est allumé.", "écrire PUBLIC_MODE=0 dans .env.")
    return Check("public_mode", OK, "Le mode « lien temporaire » est coupé.")


def check_https() -> Check:
    if settings.PUBLIC_URL.startswith("https://"):
        return Check("https", OK, f"Adresse du site{NBSP}: {settings.PUBLIC_URL}")
    return Check("https", TODO, "L'adresse du site en https:// n'est pas écrite.",
                 "écrire PUBLIC_URL=https://votre-adresse dans .env.")


def check_secret() -> Check:
    key = settings.SECRET_KEY
    if len(key) >= SECRET_MIN_LENGTH and len(set(key)) >= 5 and not key.startswith("django-insecure"):
        return Check("secret", OK, "La clé secrète est longue et propre à ce serveur.")
    return Check("secret", TODO, "La clé secrète est trop courte ou connue.",
                 f"retirer la ligne SECRET_KEY de .env{NBSP}: une clé neuve se crée au démarrage suivant.")


def check_django() -> Check:
    issues = [issue for issue in checks.run_checks(include_deployment_checks=True)
              if issue.level >= checks.WARNING and not issue.is_silenced()]
    if not issues:
        return Check("django", OK, "Le contrôle de déploiement de Django ne signale rien.")
    ids = ", ".join(sorted({issue.id for issue in issues}))
    return Check("django", TODO, f"Le contrôle de déploiement de Django signale{NBSP}: {ids}.",
                 "python manage.py check --deploy donne le détail de chaque point.")


def check_database() -> Check:
    if connection.vendor == "postgresql":
        return Check("database", OK, "Base PostgreSQL.")
    return Check("database", WARN, f"Base SQLite{NBSP}: elle suffit pour un essai sur un seul serveur.",
                 "pour la production durable, écrire DATABASE_URL=postgres://… dans .env.")


def check_migrations() -> Check:
    executor = MigrationExecutor(connections[DEFAULT_DB_ALIAS])
    pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
    if not pending:
        return Check("migrations", OK, "La base est à jour.")
    return Check("migrations", TODO, counted(len(pending), "mise à jour de la base n'est pas appliquée.",
                                             "mises à jour de la base ne sont pas appliquées."),
                 "python manage.py migrate")


def check_static() -> Check:
    if (Path(settings.STATIC_ROOT) / "staticfiles.json").exists():
        return Check("static", OK, "Les fichiers statiques sont prêts.")
    return Check("static", TODO, "Les fichiers statiques ne sont pas préparés.", "python manage.py collectstatic --noinput")


def check_media() -> Check:
    folder = Path(settings.MEDIA_ROOT)
    if folder.is_dir() and os.access(folder, os.W_OK):
        return Check("media", OK, "Le dossier des fichiers envoyés accepte l'écriture.")
    return Check("media", TODO, f"Le dossier des fichiers envoyés n'accepte pas l'écriture{NBSP}: {folder}",
                 "le créer et le donner au compte qui fait tourner l'application.")


def check_superuser() -> Check:
    if get_user_model().objects.filter(is_superuser=True, is_active=True).exists():
        return Check("superuser", OK, "Un super administrateur actif existe.")
    return Check("superuser", TODO, "Aucun super administrateur actif.", "python manage.py createsuperuser")


def check_demo_accounts() -> Check:
    """Comptes de démonstration qui ont encore le mot de passe de démonstration, connu de tous."""
    users = list(get_user_model().objects.filter(username__in=all_demo_usernames()))
    demo_hashes = {encoded for encoded in {user.password for user in users}
                   if check_password(settings.DEMO_PASSWORD, encoded)}
    found = sorted(user.username for user in users if user.password in demo_hashes)
    if not found:
        return Check("demo_accounts", OK, "Aucun compte de démonstration.")
    names = ", ".join(found[:5]) + ("…" if len(found) > 5 else "")
    return Check("demo_accounts", TODO,
                 counted(len(found), "compte de démonstration", "comptes de démonstration")
                 + f" au mot de passe connu de tous{NBSP}: {names}.",
                 "partir d'une base neuve, sans lancer demo_setup, ou désactiver ces comptes.")


def check_email() -> Check:
    if not settings.EMAIL_BACKEND.endswith("smtp.EmailBackend"):
        return Check("email", WARN, "Les courriels sont écrits dans des fichiers, pas envoyés.",
                     "couper le mode démonstration (DEMO_MODE=0) et retirer EMAIL_BACKEND de .env s'il y est.")
    if settings.EMAIL_HOST in LOCAL_HOSTS:
        return Check("email", WARN, "Aucun serveur d'envoi des courriels n'est écrit.",
                     f"écrire EMAIL_HOST, EMAIL_HOST_USER et EMAIL_HOST_PASSWORD dans .env. En attendant, les "
                     "administrateurs donnent les codes de mot de passe depuis « Membres et accès ».")
    if any(sample in settings.DEFAULT_FROM_EMAIL for sample in SAMPLE_SENDERS):
        return Check("email", WARN, "L'adresse d'envoi des courriels est encore celle de l'exemple.",
                     "écrire DEFAULT_FROM_EMAIL dans .env.")
    return Check("email", OK, f"Les courriels partent par {settings.EMAIL_HOST}.")


def check_kobo() -> Check:
    if settings.KOBO_MODE != "live":
        return Check("kobo", WARN, "Kobo est encore simulé dans l'application.",
                     "étape « Relier Kobo ou MoDa » du guide de déploiement.")
    missing = [name for name in KOBO_SETTINGS if not getattr(settings, name, "")]
    if missing:
        return Check("kobo", WARN, f"Kobo{NBSP}: il manque {', '.join(missing)}.",
                     "les écrire dans .env, puis lancer python manage.py tester_kobo.")
    if not settings.KOBO_WEBHOOK_TOKEN:
        return Check("kobo", WARN, "Kobo est relié, mais la réception en direct n'a pas de jeton.",
                     "écrire un long jeton aléatoire dans KOBO_WEBHOOK_TOKEN.")
    return Check("kobo", OK, f"Kobo relié{NBSP}: {settings.KOBO_URL}, quatre formulaires.")


def check_env_file() -> Check | None:
    env_file = Path(settings.ENV_FILE)
    if os.name != "posix" or not env_file.exists():  # droits Unix seulement ; sous Docker, pas de fichier .env
        return None
    if env_file.stat().st_mode & 0o077:
        return Check("env_file", WARN, "Le fichier .env est lisible par d'autres comptes du serveur.", "chmod 600 .env")
    return Check("env_file", OK, "Le fichier .env n'est lisible que par son propriétaire.")


def check_backups(folder: Path) -> Check:
    archives = sorted(folder.glob(f"{PREFIX}*.zip"), key=lambda path: path.stat().st_mtime) if folder.is_dir() else []
    if not archives:
        return Check("backups", WARN, f"Aucune sauvegarde dans {folder}.",
                     f"python manage.py sauvegarder --dossier {folder}, chaque nuit (tâche planifiée).")
    hours = (time.time() - archives[-1].stat().st_mtime) / 3600
    if hours > BACKUP_MAX_AGE_HOURS:
        return Check("backups", WARN, f"La dernière sauvegarde a {hours / 24:.0f}{NBSP}jours.",
                     "vérifier la tâche planifiée de la nuit.")
    age = "moins d'une heure" if hours < 1 else f"{hours:.0f}{NBSP}h"
    return Check("backups", OK, f"Dernière sauvegarde il y a {age}{NBSP}: {archives[-1].name}")


CHECKS = (check_debug, check_demo, check_public_mode, check_https, check_secret, check_django, check_database,
          check_migrations, check_static, check_media, check_superuser, check_demo_accounts, check_email, check_kobo,
          check_env_file)


def run_checks(backups: Path | None = None) -> list[Check]:
    found = [check() for check in CHECKS]
    if backups is not None:
        found.append(check_backups(Path(backups)))
    return [item for item in found if item is not None]
