"""Ce que le module Plans demande à chaque compte, en tête de l'accueil (point d'extension `todo`)."""
from __future__ import annotations

from django.urls import reverse
from django.utils.translation import gettext

from core import permissions as perms
from core.modules import Action, Todo, counted
from plans import declarations, services
from plans.models import Commitment, Cooperative, ProgressDeclaration


def _latest_declarations(cooperative) -> dict[int, ProgressDeclaration]:
    latest: dict[int, ProgressDeclaration] = {}
    for declaration in (ProgressDeclaration.objects.filter(commitment__plan__cooperative=cooperative)
                        .select_related("commitment").order_by("-declared_at", "-pk")):
        latest.setdefault(declaration.commitment_id, declaration)
    return latest


def _for_cooperative(cooperative) -> list[Todo]:
    items = []
    latest = _latest_declarations(cooperative)
    for declaration in latest.values():
        if declaration.status == ProgressDeclaration.RETURNED:
            items.append(Todo(gettext("Déclaration renvoyée par la coordination pour l'engagement %(code)s\u00a0: "
                                      "lisez sa remarque et déclarez à nouveau") % {"code": declaration.commitment.code},
                              reverse("plans:commitment", args=[declaration.commitment.code]), icon="retour"))
    pending = sum(1 for declaration in latest.values() if declaration.status == ProgressDeclaration.PENDING)
    commitments = Commitment.objects.filter(plan__cooperative=cooperative)
    late = [pk for pk, status in services.statuses_for(commitments).items()
            if status.category == services.LATE and not (pk in latest and latest[pk].status == ProgressDeclaration.PENDING)]
    if late:
        # Un seul : son formulaire de déclaration directement ; plusieurs : le plan, où chacun se choisit
        url = (reverse("plans:declare", args=[commitments.get(pk=late[0]).code]) if len(late) == 1
               else reverse("plans:coop_home"))
        items.append(Todo(counted(len(late), gettext("1 engagement en retard\u00a0: déclarez son avancement"),
                                  gettext("engagements en retard\u00a0: déclarez leur avancement")), url))
    if pending:
        items.append(Todo(counted(pending, gettext("1 déclaration attend la vérification de la coordination"),
                                  gettext("déclarations attendent la vérification de la coordination")),
                          reverse("plans:coop_home"), action=False, icon="horloge"))
    return items


def for_user(user) -> list[Todo]:
    items = []
    cooperative_id = perms.user_cooperative_id(user)
    if cooperative_id is not None:
        cooperative = Cooperative.objects.filter(pk=cooperative_id).first()
        if cooperative is not None and perms.can_declare_progress(user, cooperative):
            items += _for_cooperative(cooperative)
        return items
    if not perms.can_view_declarations(user):
        return items
    waiting = declarations.scoped(user).filter(status=ProgressDeclaration.PENDING).count()
    if not waiting:
        return items
    if perms.can_verify_declaration(user):
        items.append(Todo(counted(waiting, gettext("1 déclaration d'avancement à vérifier"),
                                  gettext("déclarations d'avancement à vérifier")),
                          reverse("plans:declarations"), icon="verifie"))
    else:
        items.append(Todo(counted(waiting, gettext("1 déclaration d'avancement attend la vérification de la coordination"),
                                  gettext("déclarations d'avancement attendent la vérification de la coordination")),
                          reverse("plans:declarations"), action=False, icon="horloge"))
    return items


def coop_actions(user, cooperative) -> list[Action]:
    """« Déclarer l'avancement » : la page du plan, où chaque engagement a son bouton."""
    if not perms.can_declare_progress(user, cooperative):
        return []
    return [Action(gettext("Déclarer l'avancement"), reverse("plans:coop_home"), icon="plans", order=10)]
