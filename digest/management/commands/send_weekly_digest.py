"""python manage.py send_weekly_digest [--date AAAA-MM-JJ] : le courriel du lundi au sous-bureau.

À planifier chaque lundi à 7 h 00 (Planificateur de tâches Windows ou cron) : voir docs/DEPLOIEMENT.md.
"""
from __future__ import annotations

from datetime import date

from django.core.management.base import BaseCommand, CommandError

from digest.mail import writes_files
from digest.services import build_weekly_digest, send_digest, sending_time


class Command(BaseCommand):
    help = "Envoie le courriel du lundi (retards et coopératives sans visite) aux comptes du sous-bureau."

    def add_arguments(self, parser):
        parser.add_argument("--date", help="Jour du courriel, AAAA-MM-JJ (envoi à 7 h 00) ; par défaut : maintenant.")

    def handle(self, *args, **options):
        at = None
        if options.get("date"):
            try:
                at = sending_time(date.fromisoformat(options["date"]))
            except ValueError as error:
                raise CommandError("Date invalide : écrivez-la AAAA-MM-JJ, par exemple 2027-04-19.") from error
        digest = build_weekly_digest(at)
        sent = send_digest(digest)
        if not sent:
            self.stdout.write("Aucun courriel envoyé : aucun compte du sous-bureau ni d'agence n'a d'adresse.")
            return
        plural = "s" if sent > 1 else ""
        where = " (fichier dans instance/courriels/)" if writes_files() else ""
        self.stdout.write(f"{sent} courriel{plural} envoyé{plural}{where} : « {digest.subject} ».")
