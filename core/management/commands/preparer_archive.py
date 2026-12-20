"""Prépare l'archive du code source proposée sur la page « À propos » : un fichier, écrit une fois par mise à jour.
À lancer avant le redémarrage du site. Sans ce fichier, le site construit l'archive au premier téléchargement."""
from django.conf import settings
from django.core.management.base import BaseCommand

from core.source import prepare_archive

BYTES_PER_MB = 1_000_000


class Command(BaseCommand):
    help = "Écrit l'archive du code source sur le disque, pour que le site l'envoie sans la construire."

    def handle(self, *args, **options):
        try:
            path = prepare_archive(settings.APP_VERSION)
        except OSError as error:
            # L'archive est un confort : une mise à jour ne s'arrête pas pour elle.
            self.stdout.write(self.style.WARNING(
                f"Archive du code source non préparée ({error}). Le site la construira au premier téléchargement."))
            return
        if path is None:
            self.stdout.write("Copie sans git : pas d'archive du code source à préparer.")
            return
        size = f"{path.stat().st_size / BYTES_PER_MB:.1f}".replace(".", ",")
        self.stdout.write(self.style.SUCCESS(f"Archive du code source prête : {path.name} ({size} Mo)."))
