from django.core.management.base import BaseCommand, CommandError

from core.demo import DemoRefused, run_demo_setup
from plans.models import Cooperative


class Command(BaseCommand):
    help = "Charge la démonstration complète : plans, Kobo simulé et synchronisation, modules, 21 comptes de test, courriel."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Vide d'abord les données de démonstration.")
        parser.add_argument("--si-vide", action="store_true", dest="if_empty",
                            help="Ne fait rien si des coopératives existent déjà (premier démarrage).")

    def handle(self, *args, **options):
        if options["if_empty"] and not options["reset"] and Cooperative.objects.exists():
            self.stdout.write("Démonstration déjà chargée : rien à faire.")
            return
        try:
            run_demo_setup(reset=options["reset"], stdout=self.stdout)
        except DemoRefused as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS("Démonstration prête."))
