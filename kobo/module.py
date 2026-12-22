"""La liaison avec Kobo (ou MoDa) : la synchronisation et, en démonstration, le formulaire Kobo simulé."""
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from core import permissions as perms
from core.modules import ModuleSpec, NavEntry


def visits_to_validate(user) -> int:
    """Nombre affiché sur « Visites à valider » : les visites reçues de Kobo que le sous-bureau n'a pas encore tranchées."""
    from kobo.views import TO_VALIDATE
    from plans.models import FollowUp

    return FollowUp.objects.filter(validation_status__in=TO_VALIDATE).count()


def can_use_simulated_form(user) -> bool:
    """Le formulaire simulé remplace le téléphone sur le site de test, tant qu'il n'est pas relié à un vrai Kobo."""
    return perms.can_simulate(user) and settings.KOBO_MODE != "live" and settings.DEMO_MODE


MODULE = ModuleSpec(
    "kobo", _("Liaison Kobo"), _("Synchronisation avec Kobo ou MoDa, réception en direct, Kobo simulé."), "synchroniser",
    order=20, urls="kobo.urls", listed=False,
    hooks={"todo": "kobo.todo.for_user"},
    nav=(
        NavEntry("validation", _("Visites à valider"), "visites", "kobo:validation", order=78, group="verifier",
                 allowed="core.permissions.can_validate", badge="kobo.module.visits_to_validate"),
        NavEntry("kobo_form", _("Formulaire Kobo"), "telephone", "kobo:simulation", order=90, group="kobo",
                 allowed="kobo.module.can_use_simulated_form"),
        NavEntry("sync", _("Liaison Kobo"), "synchroniser", "kobo:sync", order=100, group="kobo", allowed="core.permissions.can_sync"),
    ),
)
