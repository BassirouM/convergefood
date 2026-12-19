"""Règle d'accès du dossier `preuves/` : photos de preuve des visites (déclarée dans `plans/module.py`)."""
from django.db.models import Q

from core import permissions as perms


def photo_visible(user, name: str) -> bool:
    from plans.models import FollowUp

    followup = (FollowUp.objects.select_related("commitment__plan__cooperative")
                .filter(Q(photo=name) | Q(photo_thumb=name)).first())
    return followup is not None and perms.can_view_cooperative(user, followup.commitment.plan.cooperative)


def declaration_photo_visible(user, name: str) -> bool:
    """Photos jointes aux déclarations d'avancement : à qui voit la coopérative."""
    from plans.models import ProgressDeclaration

    declaration = (ProgressDeclaration.objects.select_related("commitment__plan__cooperative")
                   .filter(photo=name).first())
    return declaration is not None and perms.can_view_cooperative(user, declaration.commitment.plan.cooperative)
