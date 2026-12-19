"""Règle d'accès du dossier `documents/` : documents des coopératives (déclarée dans `registry/module.py`)."""
from core import permissions as perms


def document_visible(user, name: str) -> bool:
    from registry.models import CooperativeDocument

    document = CooperativeDocument.objects.select_related("cooperative").filter(file=name).first()
    return document is not None and perms.can_view_documents(user, document.cooperative)
