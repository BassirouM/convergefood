"""Règle d'accès du dossier `ressources/` (déclarée dans `resources/module.py`)."""
from __future__ import annotations


def resource_visible(user, name: str) -> bool:
    """Le fichier d'une ressource que ce compte voit : publiée, ou proposée par son agence, ou tout pour la coordination."""
    from resources import services

    return services.visible(user).filter(file=name).exists()
