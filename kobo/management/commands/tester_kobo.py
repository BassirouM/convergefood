"""Teste la liaison avec Kobo sans rien modifier : python manage.py tester_kobo."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from kobo.check import run_check


class Command(BaseCommand):
    help = "Dit, formulaire par formulaire, si Kobo répond avec les réglages actuels, et quoi corriger sinon."

    def handle(self, *args, **options):
        target = f"{settings.KOBO_URL} ({settings.KOBO_API})" if settings.KOBO_MODE == "live" else "Kobo simulé"
        self.stdout.write(f"Serveur : {target}")
        steps = run_check()
        for step in steps:
            style = self.style.SUCCESS if step.ok else self.style.ERROR
            self.stdout.write(style(f"{'OK    ' if step.ok else 'ÉCHEC '} {step.label} : {step.detail}"))
        failed = sum(not step.ok for step in steps)
        if failed:
            raise CommandError(f"{failed} formulaire(s) à corriger. Rien n'a été modifié.")
        self.stdout.write("Liaison prête. Rien n'a été modifié.")
