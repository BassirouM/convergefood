"""Fichiers statiques : noms avec empreinte, compressés, gardés un an par le navigateur.

`collectstatic` les prépare dans `staticfiles/`. Si la commande n'a pas été lancée, ou si un fichier a été
ajouté depuis, l'adresse reste sans empreinte et WhiteNoise sert le fichier d'origine : la page s'ouvre quand même.
"""
from __future__ import annotations

from whitenoise.storage import CompressedManifestStaticFilesStorage


class HashedStaticStorage(CompressedManifestStaticFilesStorage):
    manifest_strict = False

    def stored_name(self, name: str) -> str:
        try:
            return super().stored_name(name)
        except ValueError:
            return name
