"""Base de données : PostgreSQL quand `DATABASE_URL` est renseignée (production), sinon le fichier SQLite local.

Exemple : DATABASE_URL=postgres://compte:motdepasse@serveur:5432/convergefood?sslmode=require
Un caractère spécial du mot de passe s'écrit en code « % » (@ devient %40, / devient %2F).
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

POSTGRES_SCHEMES = ("postgres", "postgresql")
CONNECTION_SECONDS = 60  # une connexion sert plusieurs requêtes, puis elle est renouvelée
SQLITE_WAIT_SECONDS = 20
EXAMPLE = "postgres://compte:motdepasse@serveur:5432/base"


def database_settings(url: str, sqlite_path: Path) -> dict:
    """Le réglage `DATABASES["default"]`. Les messages d'erreur ne reprennent jamais l'adresse : elle contient
    le mot de passe."""
    if not url:
        return _sqlite(sqlite_path)
    parts = urlsplit(url)
    if parts.scheme not in POSTGRES_SCHEMES:
        raise ImproperlyConfigured(
            f"DATABASE_URL : seule une adresse PostgreSQL est acceptée ({EXAMPLE}). Laissez vide pour SQLite.")
    try:
        port = parts.port
    except ValueError as error:
        raise ImproperlyConfigured(f"DATABASE_URL : le port n'est pas un nombre ({EXAMPLE}).") from error
    name = unquote(parts.path.lstrip("/"))
    options = dict(parse_qsl(parts.query))
    # Le serveur est dans l'adresse, ou donné par « ?host=/dossier » pour un PostgreSQL local joint par son socket.
    if not name or not (parts.hostname or options.get("host")):
        raise ImproperlyConfigured(f"DATABASE_URL : il manque le serveur ou le nom de la base ({EXAMPLE}).")
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": name,
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        "HOST": unquote(parts.hostname or ""),
        "PORT": str(port or ""),
        "CONN_MAX_AGE": CONNECTION_SECONDS,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": options,
    }


def _sqlite(path: Path) -> dict:
    return {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": path,
        "OPTIONS": {
            # Journal à côté du fichier (pas de WAL) : le mode WAL exige que tous les accès viennent de la même
            # machine. Chez un hébergeur, la console et le site tournent sur deux machines qui partagent un disque
            # réseau : en WAL, une lecture pendant une écriture y finit en « disk I/O error ».
            "init_command": "PRAGMA journal_mode=DELETE;",
            # Une écriture attend son tour (jusqu'à `timeout` secondes) au lieu d'échouer en « base verrouillée ».
            "transaction_mode": "IMMEDIATE",
            "timeout": SQLITE_WAIT_SECONDS,
        },
    }
