"""Comptes de la coordination pour découvrir le site de test, avec un mot de passe tiré au hasard.

    python manage.py creer_comptes_essai coordination.essai1 coordination.essai2

Chaque compte a le profil « Suivi (sous-bureau) » : il confirme, valide et suit tout, sans gérer les comptes. Les
mots de passe sont écrits dans un fichier que seul le titulaire du site peut lire (par défaut
~/comptes-essai.txt) ; la commande ne les affiche jamais. Relancer la commande avec un identifiant existant lui
donne un nouveau mot de passe. Les comptes restent quand les données d'essai sont remises à zéro. Sur le site de
production, la commande ne crée rien : les comptes s'y ouvrent avec un code de premier accès."""
import re
import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core import audit
from core.accounts import all_demo_usernames
from core.management.commands.ouvrir_production import write_code_file
from core.models import AuditEntry, UserProfile

ROLE = "suivi"
ORGANIZATION = "PAM"
TITLE = "Coordination (compte d'essai)"
IDENTIFIER = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")
IDENTIFIER_MAX = 40
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # sans 0, o, 1, l ni i : rien à confondre en recopiant
GROUPS, GROUP_SIZE = 3, 4


def new_password(user) -> str:
    """Trois groupes de quatre signes (« k7mp-x4rt-9hwz »), acceptés par les règles de mot de passe du site."""
    while True:
        candidate = "-".join("".join(secrets.choice(ALPHABET) for _ in range(GROUP_SIZE)) for _ in range(GROUPS))
        try:
            password_validation.validate_password(candidate, user)
        except ValidationError:
            continue
        return candidate


class Command(BaseCommand):
    help = "Crée des comptes de la coordination sur le site de test, avec un mot de passe écrit dans un fichier."

    def add_arguments(self, parser):
        parser.add_argument("identifiants", nargs="+", help="identifiants des comptes, par exemple coordination.essai1")
        parser.add_argument("--fichier", default=str(Path.home() / "comptes-essai.txt"),
                            help="fichier où écrire les mots de passe (lisible par vous seul)")

    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Comptes d'essai : seulement sur le site de test. Rien n'est créé.")
        names = list(dict.fromkeys(options["identifiants"]))
        self.check_names(names)
        target = Path(options["fichier"]).expanduser()
        with transaction.atomic():
            lines, created = [], []
            for name in names:
                user, is_new = self.account(name)
                secret = new_password(user)
                user.set_password(secret)
                user.is_active = True
                user.save(update_fields=["password", "is_active"])
                audit.record(AuditEntry.ACCOUNT_CREATED if is_new else AuditEntry.PASSWORD_CHANGED,
                             target=user, detail="Suivi (sous-bureau), compte d'essai du site de test")
                lines.append(f"Identifiant : {name}    Mot de passe : {secret}")
                created.append((name, is_new))
            write_code_file(target, self.file_text(lines))
        for name, is_new in created:
            done = "créé (profil Suivi, sous-bureau)" if is_new else "nouveau mot de passe"
            self.stdout.write(f"Compte {name} : {done}.")
        self.stdout.write(f"Mots de passe écrits dans {target} : lisez-les, puis supprimez ce fichier après l'envoi.")

    def check_names(self, names: list[str]) -> None:
        """Refuse tout avant de créer quoi que ce soit : un compte de démonstration, un autre profil, un identifiant mal écrit."""
        demo = set(all_demo_usernames())
        for name in names:
            if len(name) > IDENTIFIER_MAX or not IDENTIFIER.match(name):
                raise CommandError(f"Identifiant refusé : {name}. Lettres minuscules sans accent, chiffres, point ou "
                                   "trait d'union, par exemple coordination.essai1. Rien n'est créé.")
            if name in demo:
                raise CommandError(f"{name} est un compte de démonstration : choisissez un autre identifiant. "
                                   "Rien n'est créé.")
            profile = UserProfile.objects.filter(user__username=name).first()
            if profile is not None and profile.role != ROLE:
                raise CommandError(f"{name} existe déjà avec un autre profil : il est laissé tel quel. Rien n'est créé.")
            if profile is None and get_user_model().objects.filter(username=name).exists():
                raise CommandError(f"{name} existe déjà sans profil : il est laissé tel quel. Rien n'est créé.")

    @staticmethod
    def account(name: str):
        """Le compte et s'il vient d'être créé ; un compte existant garde son profil Suivi."""
        user = get_user_model().objects.filter(username=name).first()
        if user is not None:
            return user, False
        user = get_user_model().objects.create_user(username=name, password=None)
        UserProfile.objects.create(user=user, role=ROLE, organization=ORGANIZATION, display_name=TITLE)
        return user, True

    @staticmethod
    def file_text(lines: list[str]) -> str:
        return "\n".join([
            "Comptes d'essai du site de test : profil Suivi (sous-bureau), sans gestion des comptes.",
            "Envoyez à chaque personne son mot de passe dans un message à part, puis supprimez ce fichier.",
            "",
            *lines,
            "",
        ])
