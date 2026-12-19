"""Écrit les formulaires Kobo de la plateforme au format XLSForm : un fichier par formulaire, à déposer dans Kobo."""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from kobo.registry import enabled_forms
from kobo.xlsform import definition, workbook_bytes

NBSP = " "


class Command(BaseCommand):
    help = "Écrit les formulaires Kobo de la plateforme au format XLSForm (un fichier .xlsx par formulaire)."

    def add_arguments(self, parser):
        parser.add_argument("--dossier", default="", help="Dossier où écrire les fichiers (par défaut : exports/).")

    def handle(self, *args, **options):
        folder = Path(options["dossier"] or settings.BASE_DIR / "exports")
        folder.mkdir(parents=True, exist_ok=True)
        forms = enabled_forms()
        for form in forms:
            path = folder / f"{form.id_string}.xlsx"
            path.write_bytes(workbook_bytes(definition(form)))
            self.stdout.write(f"{form.title}{NBSP}: {path}")
        plural = "s" if len(forms) > 1 else ""
        self.stdout.write(self.style.SUCCESS(
            f"{len(forms)} formulaire{plural} écrit{plural}. "
            f"Dans Kobo{NBSP}: « Nouveau », « Importer un XLSForm », puis « Déployer »."))
