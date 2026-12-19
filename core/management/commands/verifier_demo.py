from django.core.management.base import BaseCommand, CommandError

from core.demo import collect_demo_checks


class Command(BaseCommand):
    help = "Compare les chiffres de la plateforme à demo/attendus_demo.json : une ligne OK ou ÉCART par contrôle."

    def add_arguments(self, parser):
        parser.add_argument("--sans-simulation", action="store_true", dest="no_simulation",
                            help="Ne joue pas le scénario Kobo du jury (joué puis annulé par défaut).")

    def handle(self, *args, **options):
        checks = collect_demo_checks(simulate=not options["no_simulation"])
        for check in checks:
            self.stdout.write(check.line())
        gaps = [check for check in checks if not check.ok]
        if gaps:
            raise CommandError(f"{len(gaps)} écart(s) sur {len(checks)} contrôles.", returncode=1)
        self.stdout.write(self.style.SUCCESS(f"Tout est OK : {len(checks)} contrôles."))
