"""Règle d'accès du dossier `sbcc/` (déclarée dans `sbcc/module.py`) : photos, sons et vidéos des messages et des
conseils. Un contenu publié se voit de tout compte connecté ; une proposition qui attend le PAM, seulement du PAM et de
l'agence qui l'a proposée."""
from django.db.models import Q

FILE_FIELDS = {"SbccMessage": ("image", "image_small", "audio"),
               "CropAdvice": ("image", "image_small", "audio", "video")}


def content_visible(user, name: str) -> bool:
    if not getattr(user, "is_authenticated", False):
        return False
    from core import review
    from sbcc.models import CropAdvice, SbccMessage

    for model in (SbccMessage, CropAdvice):
        match = Q()
        for field in FILE_FIELDS[model.__name__]:
            match |= Q(**{field: name})
        if review.visible_to(model.objects.filter(match), user).exists():
            return True
    return False
