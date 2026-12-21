"""Essaie la liaison de bout en bout sur le serveur réglé : python manage.py essayer_kobo."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from kobo.formats import KoboError
from kobo.sources import close_kobo
from kobo.trial import run_trial


class Command(BaseCommand):
    help = ("Envoie une soumission d'essai par formulaire, la relit, la valide, la fait lire par la plateforme, "
            "puis la supprime. À lancer avant la mise en service, sur des formulaires vides.")

    def add_arguments(self, parser):
        parser.add_argument("--garder", action="store_true", help="Laisse les soumissions d'essai dans Kobo.")
        parser.add_argument("--forcer", action="store_true",
                            help="Fait l'essai même si un formulaire contient déjà des soumissions.")

    def handle(self, *args, **options):
        if settings.KOBO_MODE != "live":
            raise CommandError("L'essai se fait sur un vrai serveur : réglez KOBO_MODE=live, KOBO_URL et KOBO_TOKEN dans "
                               ".env. En démonstration, Kobo est simulé : utilisez « python manage.py tester_kobo ».")
        self.stdout.write(f"Serveur : {settings.KOBO_URL} ({settings.KOBO_API})")
        try:
            steps = run_trial(keep=options["garder"], force=options["forcer"])
        except KoboError as error:
            raise CommandError(str(error)) from error
        finally:
            close_kobo()
        for step in steps:
            style = self.style.SUCCESS if step.ok else self.style.ERROR
            self.stdout.write(style(f"{'OK    ' if step.ok else 'ÉCHEC '} {step.label} : {step.detail}"))
        failed = [step for step in steps if not step.ok]
        if failed:
            raise CommandError(f"{len(failed)} étape(s) en échec. {failed[0].label} : {failed[0].detail}")
        received = any(step.label.endswith("réception en direct") for step in steps)
        self.stdout.write("Liaison prouvée dans les deux sens pour les formulaires déposés : envoi, lecture, validation et "
                          f"suppression{', et réception en direct par le site' if received else ''}.")
