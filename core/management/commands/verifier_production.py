from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core import production


class Command(BaseCommand):
    help = "Contrôle avant d'ouvrir aux utilisateurs : une ligne OK, À FAIRE ou ATTENTION par point."

    def add_arguments(self, parser):
        parser.add_argument("--sauvegardes", type=Path, dest="backups",
                            help="Dossier des sauvegardes : vérifie qu'il y en a une de moins de 26 heures.")

    def handle(self, *args, **options):
        found = production.run_checks(backups=options["backups"])
        for check in found:
            self.stdout.write(f"{check.status:<10} {check.text}")
            if check.status != production.OK and check.advice:
                self.stdout.write(f"{'':<10} Que faire{production.NBSP}: {check.advice}")
        todo = [check for check in found if check.status == production.TODO]
        warnings = [check for check in found if check.status == production.WARN]
        if todo:
            raise CommandError(production.counted(len(todo), "point à faire", "points à faire")
                               + " avant d'ouvrir aux utilisateurs.", returncode=1)
        if warnings:
            self.stdout.write(self.style.WARNING(
                f"Rien de bloquant{production.NBSP}: "
                + production.counted(len(warnings), "point à surveiller", "points à surveiller") + " (ATTENTION)."))
            return
        self.stdout.write(self.style.SUCCESS(f"Prêt pour la production{production.NBSP}: tout est OK."))
