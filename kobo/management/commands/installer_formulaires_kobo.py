"""Dépose et déploie les formulaires de ce site dans le compte KoboToolbox du jeton, ou les met à jour :
python manage.py installer_formulaires_kobo."""
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from kobo import provisioning
from kobo.formats import KoboError
from kobo.http import explain
from kobo.registry import enabled_forms
from kobo.sources import close_kobo, get_kobo

BY_HAND = ("Avec Ona ou MoDa, les formulaires se déposent à la main : « python manage.py export_xlsform » écrit les "
           "fichiers, puis donnez le numéro de chaque formulaire dans .env.")


class Command(BaseCommand):
    help = ("Dépose dans le compte KoboToolbox du jeton les formulaires de ce site, les déploie, et affiche les "
            "réglages à copier dans .env. Peut être relancée : un formulaire déjà à jour n'est que lu ; celui dont une "
            "liste a changé est remplacé, puis redéployé.")

    def handle(self, *args, **options):
        if settings.KOBO_MODE != "live":
            raise CommandError("Cette commande agit sur un vrai serveur : réglez KOBO_MODE=live, KOBO_URL et KOBO_TOKEN dans .env.")
        if settings.KOBO_API != "kobotoolbox":
            raise CommandError(BY_HAND)
        forms = enabled_forms()
        problems = provisioning.not_ready(forms)
        if problems:
            raise CommandError(" ".join(problems))
        self.stdout.write(f"Serveur : {settings.KOBO_URL}")
        lines = []
        try:
            account = provisioning.Account(get_kobo())
            for form in forms:
                try:
                    installed = account.install(form)
                except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                    raise KoboError(f"{form.kobo_title} : {explain(error, form, writing=True)}") from error
                self.stdout.write(self.style.SUCCESS(f"OK     {form.kobo_title} : {installed.summary} ({installed.uid})."))
                lines.append(f"{form.live_setting}={installed.uid}")
        except KoboError as error:
            self._settings(lines)
            raise CommandError(str(error)) from error
        finally:
            close_kobo()
        self._settings(lines)

    def _settings(self, lines):
        if lines:
            self.stdout.write("À copier dans .env :")
            self.stdout.write("\n".join(lines))
