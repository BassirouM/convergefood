"""Sauvegarde : une archive datée avec la base et les fichiers envoyés, relue avant d'être gardée.

Le fichier `.env` (secrets) n'y est jamais : il se garde à part.
"""
from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import tempfile
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connection

PREFIX = "convergefood-sauvegarde-"
STAMP = "%Y%m%d-%H%M%S"
KEEP_DEFAULT = 14  # archives gardées (deux semaines de sauvegardes de nuit)
PG_DUMP_SECONDS = 30 * 60
SQLITE_WAIT_SECONDS = 60  # attente d'une base occupée avant d'abandonner
SQLITE_PAGES_PER_STEP = 2000
SQLITE_BUSY_CODES = (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED)
PG_DUMP_MAGIC = b"PGDMP"
SQLITE_NAME, POSTGRES_NAME = "base.sqlite3", "base.dump"
SESSION_TABLE = "django_session"  # les sessions ouvertes : qui les lirait pourrait les reprendre


class BackupError(Exception):
    """Sauvegarde impossible : le message dit pourquoi."""


@dataclass(frozen=True)
class BackupResult:
    archive: Path
    database_file: str
    media_files: int | None  # None : fichiers envoyés non compris
    size_bytes: int
    removed: tuple[Path, ...]


# --- SQLite ---------------------------------------------------------------------------------------------------

def copy_sqlite(source: sqlite3.Connection, target_path: Path, wait_seconds: float = SQLITE_WAIT_SECONDS) -> None:
    """Copie cohérente faite par SQLite lui-même : l'application peut continuer d'écrire pendant ce temps.
    Si la base reste occupée, la copie s'arrête au bout de `wait_seconds` : sans cela, elle attendrait sans fin."""
    busy_since: list[float] = []

    def watch(status: int, remaining: int, total: int) -> None:
        if status not in SQLITE_BUSY_CODES:
            busy_since.clear()
            return
        if not busy_since:
            busy_since.append(time.monotonic())
        if time.monotonic() - busy_since[0] > wait_seconds:
            raise BackupError("la base est restée occupée trop longtemps")

    target = sqlite3.connect(target_path)
    try:
        source.backup(target, pages=SQLITE_PAGES_PER_STEP, progress=watch, sleep=0.1)
    finally:
        target.close()


def check_sqlite(path: Path) -> None:
    try:
        copy = sqlite3.connect(path)
        try:
            verdict = copy.execute("PRAGMA integrity_check").fetchone()[0]
            tables = copy.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
        finally:
            copy.close()
    except sqlite3.DatabaseError as error:
        raise BackupError("la copie de la base est illisible") from error
    if verdict != "ok" or not tables:
        raise BackupError("la copie de la base est abîmée ou vide")


def drop_sessions(path: Path) -> None:
    """Retire les sessions ouvertes d'une copie SQLite. Les lignes effacées restent lisibles dans le fichier tant
    qu'il n'est pas réécrit : VACUUM le réécrit."""
    try:
        copy = sqlite3.connect(path)
        try:
            known = copy.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                                 (SESSION_TABLE,)).fetchone()
            if known:
                with copy:
                    copy.execute(f"DELETE FROM {SESSION_TABLE}")
                copy.execute("VACUUM")
        finally:
            copy.close()
    except sqlite3.Error as error:
        raise BackupError("les sessions ouvertes n'ont pas pu être retirées de la copie") from error


# --- PostgreSQL -----------------------------------------------------------------------------------------------

def find_pg_dump() -> str:
    found = os.environ.get("PG_DUMP") or shutil.which("pg_dump")
    if not found:
        raise BackupError("pg_dump est introuvable : installez le client PostgreSQL sur ce serveur, "
                          "ou donnez son chemin dans la variable PG_DUMP")
    return found


def pg_dump_command(database: dict, target: Path, pg_dump: str, with_sessions: bool = True) -> tuple[list[str], dict]:
    """La commande et son environnement. Le mot de passe passe par l'environnement : la ligne de commande est
    visible des autres comptes du serveur."""
    command = [pg_dump, "--format=custom", "--no-owner", "--no-privileges", "--no-password", f"--file={target}"]
    if not with_sessions:
        command.append(f"--exclude-table-data={SESSION_TABLE}")
    for option, key in (("--host", "HOST"), ("--port", "PORT"), ("--username", "USER")):
        if database.get(key):
            command.append(f"{option}={database[key]}")
    command.append(database["NAME"])
    environment = dict(os.environ)
    if database.get("PASSWORD"):
        environment["PGPASSWORD"] = database["PASSWORD"]
    ssl_mode = (database.get("OPTIONS") or {}).get("sslmode")
    if ssl_mode:
        environment["PGSSLMODE"] = ssl_mode
    return command, environment


def dump_postgres(database: dict, target: Path, with_sessions: bool = True) -> None:
    command, environment = pg_dump_command(database, target, find_pg_dump(), with_sessions)
    try:
        result = subprocess.run(command, env=environment, capture_output=True, text=True, errors="replace",
                                timeout=PG_DUMP_SECONDS, check=False)
    except subprocess.TimeoutExpired as error:
        raise BackupError("pg_dump n'a pas fini à temps") from error
    if result.returncode != 0:
        reason = (result.stderr.strip().splitlines() or ["raison inconnue"])[-1]
        raise BackupError(f"pg_dump a échoué ({reason})")
    with target.open("rb") as dump:
        if dump.read(len(PG_DUMP_MAGIC)) != PG_DUMP_MAGIC:
            raise BackupError("la copie de la base est illisible")


# --- Archive --------------------------------------------------------------------------------------------------

def copy_database(work: Path, with_sessions: bool = True) -> Path:
    if connection.vendor == "sqlite":
        target = work / SQLITE_NAME
        connection.ensure_connection()
        copy_sqlite(connection.connection, target)
        if not with_sessions:
            drop_sessions(target)
        check_sqlite(target)
        return target
    if connection.vendor == "postgresql":
        target = work / POSTGRES_NAME
        dump_postgres(connection.settings_dict, target, with_sessions)
        return target
    raise BackupError(f"base de données non prise en charge ({connection.vendor})")


def add_media(archive: zipfile.ZipFile, media_root: Path) -> int:
    count = 0
    for path in sorted(media_root.rglob("*")):
        if path.is_file():
            archive.write(path, f"media/{path.relative_to(media_root).as_posix()}")
            count += 1
    return count


def _notice(moment: datetime, database_file: str, media_files: int | None, with_sessions: bool = True) -> str:
    media_line = ("Fichiers envoyés : non compris dans cette archive." if media_files is None
                  else f"Fichiers envoyés : {media_files}, dans le dossier media/.")
    restore = ("copier base.sqlite3 à la place de instance/db.sqlite3" if database_file == SQLITE_NAME
               else "pg_restore --clean --if-exists --no-owner -d <base> base.dump")
    return "\n".join([
        "Sauvegarde de ConvergeFood",
        f"Date : {moment:%d/%m/%Y à %H:%M}",
        f"Version de l'application : {settings.APP_VERSION}",
        f"Base de données : {database_file}",
        media_line,
        *([] if with_sessions else ["Sessions ouvertes : non comprises. Après une restauration, chacun se reconnecte."]),
        "",
        "Pour restaurer : arrêter l'application, " + restore + ",",
        "remettre le dossier media/ à la place de instance/media/, puis redémarrer l'application.",
        "",
        "Le fichier .env (secrets) n'est pas dans cette archive : gardez-le à part, dans un coffre de mots de passe.",
        "",
    ])


def prune(folder: Path, keep: int) -> tuple[Path, ...]:
    """Ne garde que les `keep` archives les plus récentes (0 = tout garder). Ne touche à aucun autre fichier."""
    if keep <= 0:
        return ()
    archives = sorted(folder.glob(f"{PREFIX}*.zip"))  # le nom porte la date : l'ordre des noms est celui du temps
    old = tuple(archives[:-keep])
    for path in old:
        path.unlink()
    return old


def create(folder: Path, with_media: bool = True, keep: int = KEEP_DEFAULT, now: datetime | None = None,
           with_sessions: bool = True) -> BackupResult:
    """`with_sessions=False` pour une archive qui quitte le serveur : elle ne doit ouvrir la session de personne."""
    moment = now or datetime.now()
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{PREFIX}{moment.strftime(STAMP)}.zip"
    partial = final.with_name(final.name + ".part")  # tant que l'archive n'est pas relue, elle n'a pas son nom
    try:
        with tempfile.TemporaryDirectory(prefix="en-cours-", dir=folder) as work:
            database_copy = copy_database(Path(work), with_sessions)
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(database_copy, database_copy.name)
                media_files = add_media(archive, Path(settings.MEDIA_ROOT)) if with_media else None
                archive.writestr("LISEZ-MOI.txt", _notice(moment, database_copy.name, media_files, with_sessions))
            with zipfile.ZipFile(partial) as archive:
                if archive.testzip() is not None:
                    raise BackupError("l'archive est abîmée")
        partial.replace(final)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return BackupResult(final, database_copy.name, media_files, final.stat().st_size, prune(folder, keep))
