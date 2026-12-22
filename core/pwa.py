"""Application installable : version des fichiers statiques et fichiers gardés pour le hors-ligne."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import get_template
from django.templatetags.static import static

OFFLINE_URL = "/hors-ligne/"
# Page montrée quand un envoi de formulaire est gardé sur le téléphone faute de réseau.
KEPT_URL = "/hors-ligne/envoi-garde/"
# Fichiers liés avec « ?v=… » dans layout.html : l'adresse change dès que leur contenu change.
VERSIONED_FILES = ("css/app.css", "js/app.js")
# Seulement ce qu'il faut au premier écran : sur un réseau 3G, chaque kilo-octet de la première ouverture compte.
# Les autres fichiers (polices des alphabets étendus, icônes d'installation) sont gardés à leur première utilisation.
PRECACHED_FILES = (
    "fonts/fonts.css",
    "fonts/atkinson-hyperlegible-latin-400-normal.woff2",
    "fonts/atkinson-hyperlegible-latin-700-normal.woff2",
)
# Gabarits des deux pages gardées d'avance (OFFLINE_URL, KEPT_URL) : ils comptent dans la version, sinon un téléphone
# qui a déjà l'application garderait l'ancienne page après une mise à jour.
PRECACHED_TEMPLATES = ("layout.html", "core/hors_ligne.html", "core/_page_hors_ligne.html", "core/envoi_garde.html",
                       "core/_page_envoi_garde.html")
# Jamais gardé par le navigateur : administration, Kobo simulé, démonstration,
# photos privées, API, connexion. Les envois (POST) ne passent jamais par le cache.
NEVER_CACHED = ("/admin/", "/kobo-mock/", "/demo/", "/media/", "/api/", "/connexion/", "/deconnexion/")
# Ouverte sans réseau depuis l'écran d'accueil, l'adresse « / » montre la dernière page gardée.
START_FALLBACKS = ("/ma-cooperative/", "/tableau-de-bord/")


def _template_sources() -> list[str]:
    return [get_template(name).template.source for name in PRECACHED_TEMPLATES]


def _digest() -> str:
    digest = hashlib.sha256(settings.APP_VERSION.encode())
    for name in VERSIONED_FILES + PRECACHED_FILES:
        path = finders.find(name)
        if path:
            with open(path, "rb") as handle:
                digest.update(handle.read())
    for source in _template_sources():
        digest.update(source.encode())
    for folder in settings.LOCALE_PATHS:  # une traduction nouvelle fait reprendre les pages gardées
        for path in sorted(Path(folder).glob("*/LC_MESSAGES/*.mo")):
            digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


_digest_once = lru_cache(maxsize=1)(_digest)


def static_version() -> str:
    """Empreinte des fichiers statiques : recalculée à chaque fois en mode DEBUG, une fois sinon."""
    return _digest() if settings.DEBUG else _digest_once()


def versioned_static(name: str) -> str:
    return f"{static(name)}?v={static_version()}"


def precache_urls() -> list[str]:
    return [OFFLINE_URL, KEPT_URL, *(versioned_static(name) for name in VERSIONED_FILES),
            *(static(name) for name in PRECACHED_FILES)]
