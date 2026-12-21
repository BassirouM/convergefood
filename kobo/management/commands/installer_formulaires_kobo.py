"""Dépose et déploie les formulaires de ce site dans le compte KoboToolbox du jeton, ou les met à jour, puis branche la
réception en direct : python manage.py installer_formulaires_kobo --fichier .env"""
import secrets
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from kobo import provisioning
from kobo.envfile import save
from kobo.formats import KoboError
from kobo.http import explain
from kobo.registry import enabled_forms
from kobo.sources import close_kobo, get_kobo

BY_HAND = ("Avec Ona ou MoDa, les formulaires se déposent à la main : « python manage.py export_xlsform » écrit les "
           "fichiers, puis donnez le numéro de chaque formulaire dans .env.")
NO_PUBLIC_ADDRESS = ("Réception en direct non branchée : l'adresse publique du site, en https (PUBLIC_URL dans .env), "
                     "manque. Les soumissions arriveront à la synchronisation suivante.")
NO_KEY = ("Réception en direct non branchée : le site n'a pas encore de clé de réception. Relancez la commande avec "
          "« --fichier .env » : elle la crée, sans l'afficher. D'ici là, les soumissions arrivent à la synchronisation "
          "suivante.")
KEY_CREATED = ("Clé de réception créée et rangée dans {path}, sans être affichée. Rechargez le site pour qu'il reçoive "
               "les soumissions que Kobo lui envoie.")
KEY_BYTES = 32  # 43 caractères une fois écrite


def sentence(text: str) -> str:
    return text if text.endswith(".") else f"{text}."


class Command(BaseCommand):
    help = ("Dépose dans le compte KoboToolbox du jeton les formulaires de ce site qui ont des réponses à proposer, les "
            "déploie et branche leur réception en direct. Peut être relancée : un formulaire déjà à jour n'est que lu ; "
            "celui dont une liste a changé est remplacé, puis redéployé. La plateforme retient l'identifiant de chaque "
            "formulaire : rien à recopier dans .env.")

    def add_arguments(self, parser):
        parser.add_argument("--fichier", help="Fichier des réglages du site (.env). La clé de réception en direct y est "
                                              "créée si elle manque ; elle n'est jamais affichée.")

    def handle(self, *args, **options):
        if settings.KOBO_MODE != "live":
            raise CommandError("Cette commande agit sur un vrai serveur : réglez KOBO_MODE=live, KOBO_URL et KOBO_TOKEN dans .env.")
        if settings.KOBO_API != "kobotoolbox":
            raise CommandError(BY_HAND)
        forms = enabled_forms()
        reasons = {form.key: provisioning.waiting(form) for form in forms}
        if provisioning.NO_COOPERATIVE in reasons.values():
            raise CommandError(provisioning.NO_COOPERATIVE)
        token, notes = self._reception_key(options.get("fichier"))
        self.stdout.write(f"Serveur : {settings.KOBO_URL}")
        try:
            account = provisioning.Account(get_kobo())
            for form in forms:
                if reasons[form.key]:
                    self.stdout.write(self.style.WARNING(f"ATTENTE {form.kobo_title} : {reasons[form.key]}"))
                    continue
                try:
                    installed = account.install(form, token=token)
                except (requests.RequestException, ValueError, KeyError, TypeError) as error:
                    raise KoboError(f"{form.kobo_title} : {explain(error, form, writing=True)}") from error
                reception = f", {installed.reception}" if installed.reception else ""
                refused = installed.reception.startswith(provisioning.RECEPTION_REFUSED)
                style = self.style.WARNING if refused else self.style.SUCCESS
                self.stdout.write(style(sentence(f"OK     {form.kobo_title} : {installed.summary} ({installed.uid})"
                                                 f"{reception}")))
        except KoboError as error:
            raise CommandError(str(error)) from error
        finally:
            close_kobo()
        for note in notes:
            self.stdout.write(note)

    def _reception_key(self, path: str | None) -> tuple[str, list[str]]:
        """La clé de réception à donner à Kobo, et ce qu'il faut en dire. Elle est créée dans le fichier des réglages si
        elle manque ; le site la lit au rechargement suivant."""
        if not provisioning.public_site():
            return settings.KOBO_WEBHOOK_TOKEN, [NO_PUBLIC_ADDRESS]
        if settings.KOBO_WEBHOOK_TOKEN:
            return settings.KOBO_WEBHOOK_TOKEN, []
        if not path:
            return "", [NO_KEY]
        token = secrets.token_urlsafe(KEY_BYTES)
        save(Path(path), {"KOBO_WEBHOOK_TOKEN": token})
        return token, [KEY_CREATED.format(path=path)]
