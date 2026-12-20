"""Ouvre la production sur une base neuve : les listes de référence et le premier super administrateur.

    python manage.py ouvrir_production --identifiant coordination@exemple.org

Le compte n'a pas de mot de passe : la commande donne un code de premier accès, à usage unique. Sur le site, la
personne ouvre « Entrer un code », tape son adresse et le code, puis choisit son mot de passe. Relancer la commande
avec la même adresse donne un nouveau code (code perdu ou périmé)."""
import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from core import codes, production

OWNER_ONLY = 0o600


def write_code_file(path: Path, text: str) -> None:
    """Écrit le code dans un fichier que seul son propriétaire peut lire, même si le fichier existait déjà."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    os.chmod(path, OWNER_ONLY)


class Command(BaseCommand):
    help = "Ouvre la production sur une base neuve : listes de référence et premier super administrateur."

    def add_arguments(self, parser):
        parser.add_argument("--identifiant", default="",
                            help="Adresse de courriel du premier super administrateur : ce sera son identifiant.")
        parser.add_argument("--nom", default=production.FIRST_NAME,
                            help="Nom ou fonction montré aux autres comptes.")
        parser.add_argument("--fichier-code", type=Path, dest="fichier_code",
                            help="Écrit le code dans ce fichier, lisible par son seul propriétaire, au lieu de l'afficher.")

    def handle(self, *args, **options):
        try:
            opening = production.open_production(options["identifiant"], options["nom"])
        except production.Refused as refused:
            raise CommandError(str(refused)) from refused
        identifier = opening.account.get_username()
        validity = f"Valable {codes.GIVEN_VALIDITY.days} jours, une seule fois."
        self.stdout.write(f"Premier super administrateur créé : {identifier}" if opening.created
                          else f"Nouveau code pour le super administrateur {identifier}")
        target = options["fichier_code"]
        if target is None:
            self.stdout.write(f"Code de premier accès : {codes.spaced(opening.code)}")
        else:
            write_code_file(target, f"Code de premier accès de {identifier} : {codes.spaced(opening.code)}\n"
                                    f"{validity} Supprimez ce fichier après usage.\n")
            self.stdout.write(f"Le code de premier accès est dans le fichier : {target}")
        self.stdout.write(validity)
        self.stdout.write("Sur le site : « Entrer un code », cette adresse, le code, puis le mot de passe choisi.")
