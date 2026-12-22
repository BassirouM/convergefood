"""Ce que le registre demande à chaque compte, en tête de l'accueil (point d'extension `todo`)."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext

from core import permissions as perms
from core.modules import Action, Todo, counted
from plans.models import Cooperative
from registry import services
from registry.models import SheetUpdate


def _for_cooperative(user, cooperative) -> list[Todo]:
    if not perms.can_edit_sheet(user, cooperative):
        return []
    if services.pending_update(cooperative) is not None:
        return [Todo(gettext("La mise à jour de la fiche attend la confirmation de la coordination"), reverse("registry:coop_home"),
                     action=False, icon="horloge")]
    decision = services.latest_decision(cooperative)
    if decision is not None and decision.status == SheetUpdate.RETURNED:
        return [Todo(gettext("Fiche renvoyée par la coordination\u00a0: lisez sa remarque et corrigez-la"),
                     reverse("registry:sheet_edit"), icon="retour")]
    # Premier jour d'une coopérative importée : sa fiche n'a jamais été confirmée et des informations manquent.
    missing = services.missing_count(cooperative)
    if missing and services.sheet_of(cooperative).confirmed_at is None:
        return [Todo(gettext("Complétez la fiche de la coopérative\u00a0: %(missing)s") % {
                         "missing": counted(missing, gettext("1 information manque"), gettext("informations manquent"))},
                     reverse("registry:sheet_edit"), icon="cooperative")]
    return []


def for_user(user) -> list[Todo]:
    cooperative_id = perms.user_cooperative_id(user)
    if cooperative_id is not None:
        cooperative = Cooperative.objects.filter(pk=cooperative_id).first()
        return _for_cooperative(user, cooperative) if cooperative is not None else []
    if not perms.can_view_updates(user):
        return []
    waiting = services.scoped_updates(user).filter(status=SheetUpdate.PENDING).count()
    if not waiting:
        return []
    if perms.can_confirm_update(user):
        return [Todo(counted(waiting, gettext("1 mise à jour de fiche à confirmer"),
                             gettext("mises à jour de fiche à confirmer")),
                     reverse("registry:updates"), icon="verifie")]
    return [Todo(counted(waiting, gettext("1 mise à jour de fiche attend la confirmation de la coordination"),
                         gettext("mises à jour de fiche attendent la confirmation de la coordination")),
                 reverse("registry:updates"), action=False, icon="horloge")]


def coop_actions(user, cooperative) -> list[Action]:
    """Mettre à jour la fiche (sauf si une mise à jour attend déjà le PAM) et ajouter un document."""
    actions = []
    if perms.can_edit_sheet(user, cooperative) and services.pending_update(cooperative) is None:
        actions.append(Action(gettext("Mettre à jour la fiche"), reverse("registry:sheet_edit"), icon="cooperative", order=40))
    if perms.can_manage_documents(user, cooperative):
        actions.append(Action(gettext("Ajouter un document"), reverse("registry:coop_document_add"), icon="document", order=30))
    return actions
