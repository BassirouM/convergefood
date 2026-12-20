"""Charge les listes de référence des modules actifs (articles de stock, produits des prix, marchés ; sur le site de
démonstration, aussi les messages de nutrition et les conseils par filière d'exemple). À lancer après `migrate` à
la mise en service, puis après chaque mise à jour : la commande ajoute ce qui manque et ne change rien à ce qui
existe."""
from django.core.management.base import BaseCommand

from core import references


class Command(BaseCommand):
    help = "Ajoute les listes de référence qui manquent (sans toucher à ce qui existe)."

    def handle(self, *args, **options):
        results = references.load_all()
        for reference, added in results:
            self.stdout.write(f"{reference.label} : {added} ajouté(s), {reference.count()} en tout")
        if not any(added for _reference, added in results):
            self.stdout.write("Listes de référence : rien à ajouter, tout est déjà chargé.")
        else:
            self.stdout.write(self.style.SUCCESS("Listes de référence chargées."))
