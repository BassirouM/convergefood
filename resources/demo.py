"""Ressources du site de test : quelques exemples pour les formations. Rien n'est chargé en production."""
from __future__ import annotations

from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from core import review
from registry.pdf import one_page
from resources.models import ARTICLE, EVALUATION, FACTSHEET, PRODOC, Resource

FOOTER = "Exemple du site de test ConvergeFood, pour les formations. Ce n'est pas un document du programme."

SAMPLES = (
    (PRODOC, "Document de projet ConvergeFood (exemple)", date(2026, 3, 2),
     "Objectifs, zones d'intervention, partenaires et cadre de résultats du programme.",
     ["Exemple de document de projet, pour apprendre à se servir de la rubrique.",
      "Programme conjoint dans l'Extrême-Nord, l'Adamaoua et l'Est.",
      "Résultat 1 : des coopératives mieux organisées et mieux gérées.",
      "Résultat 2 : une production plus variée, mieux conservée et mieux vendue.",
      "Résultat 3 : une meilleure nutrition des ménages membres."]),
    (EVALUATION, "Évaluation des coopératives, situation de référence (exemple)", date(2026, 9, 30),
     "Profil de maturité de chaque coopérative : gouvernance, gestion, production, commercialisation, nutrition.",
     ["Exemple de rapport d'évaluation, pour apprendre à se servir de la rubrique.",
      "Dix domaines notés sur 100 pour chaque coopérative.",
      "La fiche de chaque coopérative garde cette situation de référence."]),
    (FACTSHEET, "Fiche d'information du programme, décembre 2026 (exemple)", date(2026, 12, 1),
     "Le programme en une page : coopératives accompagnées, engagements, premiers résultats.",
     ["Exemple de fiche d'information, pour apprendre à se servir de la rubrique.",
      "Chaque coopérative accompagnée suit son plan d'engagement dans l'application."]),
)
ARTICLE_LINK = ("Fonds commun pour les objectifs de développement durable", "https://www.jointsdgfund.org/",
                date(2026, 11, 15), "Le site du bailleur : ses programmes conjoints et ses publications.")


def reset() -> None:
    from core.demo import clear_media_folder
    from resources.models import FOLDER

    Resource.objects.all().delete()
    clear_media_folder(FOLDER)


def load() -> str:
    author = get_user_model().objects.filter(username="admin").first()
    for category, title, day, summary, lines in SAMPLES:
        item = Resource(title=title, category=category, summary=summary, document_date=day,
                        review_status=review.PUBLISHED, proposed_by=author, reviewed_by=author)
        content = one_page(title, lines, FOOTER)
        item.size = len(content)
        item.file.save("exemple.pdf", ContentFile(content), save=False)
        item.save()
    title, link, day, summary = ARTICLE_LINK
    Resource.objects.create(title=title, category=ARTICLE, summary=summary, document_date=day, link=link,
                            review_status=review.PUBLISHED, proposed_by=author, reviewed_by=author)
    return f"Ressources du projet : {len(SAMPLES) + 1} exemples."
