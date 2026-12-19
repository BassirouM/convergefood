"""Sauvegarde la base et les fichiers envoyés : python manage.py sauvegarder [--dossier D] [--garder N]."""
import zipfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core import backup

BYTES_PER_MEGABYTE = 1024 * 1024


class Command(BaseCommand):
    help = "Sauvegarde la base et les fichiers envoyés dans une archive datée, relue avant d'être gardée."

    def add_arguments(self, parser):
        parser.add_argument("--dossier", default=str(Path(settings.INSTANCE_DIR) / "sauvegardes"),
                            help="Dossier des archives (par défaut : instance/sauvegardes).")
        parser.add_argument("--garder", type=int, default=backup.KEEP_DEFAULT,
                            help="Nombre d'archives gardées ; les plus anciennes sont supprimées (0 = tout garder).")
        parser.add_argument("--sans-medias", action="store_true",
                            help="Ne sauvegarde que la base (les fichiers envoyés sont copiés par un autre moyen).")

    def handle(self, *args, **options):
        try:
            result = backup.create(Path(options["dossier"]), with_media=not options["sans_medias"],
                                   keep=options["garder"])
        except (backup.BackupError, OSError, zipfile.BadZipFile) as error:
            raise CommandError(f"Sauvegarde impossible : {error}.") from error
        size = f"{result.size_bytes / BYTES_PER_MEGABYTE:.1f}".replace(".", ",")
        media = "base seule" if result.media_files is None else f"{result.media_files} fichiers envoyés"
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde relue et gardée : {result.archive} ({size} Mo, {media})."))
        if result.removed:
            self.stdout.write(f"Anciennes archives supprimées : {len(result.removed)}.")
