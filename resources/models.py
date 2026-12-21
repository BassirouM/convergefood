"""Ressources du projet : document de projet, évaluations des coopératives, fiches d'information, articles…

Réservées à la coordination, aux agences des Nations unies, au MINADER et aux autres institutions. Une ressource ajoutée
par la coordination est publiée tout de suite ; celle d'une agence attend sa validation (`core/review.py`).
"""
from __future__ import annotations

import secrets
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from django.db import models
from django.utils.text import slugify

from core import dates
from core.review import Reviewed

FOLDER = "ressources"  # dossier des fichiers, gardé par la règle d'accès du module (resources/media.py)

PRODOC, EVALUATION, FACTSHEET, REPORT, ARTICLE, PRESENTATION, OTHER = (
    "prodoc", "evaluation", "fiche", "rapport", "article", "presentation", "autre")
CATEGORIES = [
    (PRODOC, "Document de projet (ProDoc)"),
    (EVALUATION, "Évaluations des coopératives"),
    (FACTSHEET, "Fiches d'information"),
    (REPORT, "Rapports"),
    (ARTICLE, "Articles et publications"),
    (PRESENTATION, "Présentations"),
    (OTHER, "Autres ressources"),
]


def resource_path(instance, filename: str) -> str:
    """« ressources/evaluation-des-cooperatives-3f2a9c1d.pdf » : un nom sans accent ni espace, impossible à deviner."""
    extension = PurePosixPath(filename).suffix.lower().lstrip(".") or "bin"
    stem = slugify(instance.title)[:50].strip("-") or "ressource"
    return f"{FOLDER}/{stem}-{secrets.token_hex(4)}.{extension}"


class Resource(Reviewed):
    title = models.CharField("titre", max_length=160)
    category = models.CharField("type", max_length=12, choices=CATEGORIES)
    summary = models.CharField("en quelques mots", max_length=300, blank=True)
    document_date = models.DateField("date du document")
    file = models.FileField("fichier", upload_to=resource_path, max_length=200, blank=True)
    size = models.PositiveIntegerField("taille (octets)", default=0)
    link = models.URLField("lien", max_length=500, blank=True)
    added_at = models.DateTimeField("ajoutée le", default=dates.now)

    class Meta:
        verbose_name = "ressource du projet"
        verbose_name_plural = "ressources du projet"
        ordering = ["-document_date", "-id"]

    def __str__(self) -> str:
        return self.title

    @property
    def extension(self) -> str:
        return PurePosixPath(self.file.name or "").suffix.lower().lstrip(".")

    @property
    def link_host(self) -> str:
        """« jointsdgfund.org » pour un lien vers https://www.jointsdgfund.org/… : le lecteur sait où il va."""
        host = urlsplit(self.link).hostname or ""
        return host.removeprefix("www.")
