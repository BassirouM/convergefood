from django.core.management.base import BaseCommand, CommandError

from kobo.registry import get_form
from kobo.sync import clear_local_copies, sync_all, sync_summary


class Command(BaseCommand):
    help = "Lit Kobo (tous les formulaires actifs) et met la plateforme à jour, comme « Synchroniser maintenant »."

    def add_arguments(self, parser):
        parser.add_argument("--reconstruire", action="store_true",
                            help="Efface la copie locale des données venues de Kobo, puis relit tout Kobo. Kobo n'est pas touché.")

    def handle(self, *args, **options):
        if options["reconstruire"]:
            removed = clear_local_copies()
            self.stdout.write(f"Copie locale effacée : {removed} enregistrements. Kobo reste intact ; relecture complète.")
        runs = sync_all()
        for run in runs:
            self.stdout.write(f"{get_form(run.form).title} : {sync_summary(run)}")
            for error in run.errors:
                self.stdout.write(f"  {error}")
        if any(run.failed for run in runs):
            raise CommandError("Kobo n'a pas répondu pour au moins un formulaire.", returncode=1)
