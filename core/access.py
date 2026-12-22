"""Accès des membres de coopérative : demande, décision, retrait.

Règles (voir aussi core/permissions.py) :
- un membre qui installe l'application demande l'accès à sa coopérative ; il ne voit rien avant la décision ;
- l'administrateur de la coopérative décide pour la sienne ; le super administrateur pour toutes ;
- seul le super administrateur donne l'accès à toutes les coopératives ou nomme un autre administrateur ;
- l'administrateur de la coopérative peut aussi ajouter lui-même un membre ; le super administrateur crée tout compte
  (sauf super administrateur), le désactive ou le réactive.
Chaque décision garde son auteur et sa date (`AccessRequest`).
"""
from __future__ import annotations

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.base_user import BaseUserManager
from django.db import transaction
from django.db.models import Q
from django.utils import translation
from django.utils.translation import gettext, gettext_lazy

from core import audit, dates
from core import permissions as perms
from core.models import ROLES, AccessRequest, AuditEntry, OneTimeCode, UserProfile
from core.text import fold
from core.text_db import french_order

logger = logging.getLogger(__name__)

ACCEPT, REFUSE, REVOKE, ALL, ADMINISTRATOR = "accepter", "refuser", "retirer", "toutes", "administrateur"
ACTIONS = (ACCEPT, REFUSE, REVOKE, ALL, ADMINISTRATOR)
# Libellé du bouton et style : « primary », « secondary » ou « confirm » (demande une confirmation).
ACTION_BUTTONS = {
    ACCEPT: (gettext_lazy("Accepter"), "primary"),
    REFUSE: (gettext_lazy("Refuser"), "secondary"),
    REVOKE: (gettext_lazy("Retirer l'accès"), "confirm"),
    ADMINISTRATOR: (gettext_lazy("Nommer administrateur"), "secondary"),
    ALL: (gettext_lazy("Accès à toutes les coopératives"), "secondary"),
}
SUPER_ADMIN_ACTIONS = (ALL, ADMINISTRATOR)
# « Désactiver » et « Réactiver » un compte (super administrateur seulement), dans l'adresse de l'action.
ACCOUNT_STATES = {"desactiver": False, "reactiver": True}
STAFF_GROUPS = (
    (perms.ADMIN, gettext_lazy("Super administrateurs")),
    (perms.SUIVI, gettext_lazy("Sous-bureau")),
    (perms.LECTEUR, gettext_lazy("Agences et institutions")),
    (perms.AGENCY_ADMIN, gettext_lazy("Administrateurs des agences")),
    (perms.AGENT, gettext_lazy("Agents des partenaires")),
)
# Ligne du journal des accès écrite pour chaque décision.
JOURNAL_ACTIONS = {
    ACCEPT: AuditEntry.ACCESS_GIVEN,
    REFUSE: AuditEntry.ACCESS_REFUSED,
    REVOKE: AuditEntry.ACCESS_REMOVED,
    ALL: AuditEntry.ACCESS_ALL,
    ADMINISTRATOR: AuditEntry.ADMINISTRATOR_NAMED,
}
ROW_RELATIONS = ("profile", "profile__cooperative", "profile__partner", "access_request", "access_request__cooperative",
                 "access_request__decided_by__profile")
DONE_MESSAGES = {
    ACCEPT: gettext_lazy("Accès donné à « {name} »."),
    REFUSE: gettext_lazy("Demande de « {name} » refusée."),
    REVOKE: gettext_lazy("Accès retiré à « {name} »."),
    ALL: gettext_lazy("« {name} » voit maintenant toutes les coopératives, en lecture seule."),
    ADMINISTRATOR: gettext_lazy("« {name} » administre maintenant la coopérative {cooperative}."),
}


class AccessError(Exception):
    """Action impossible pour ce compte (déjà décidée, administrateur, etc.) : message en français."""


def target_cooperative(user):
    """Coopérative concernée : celle du compte, sinon celle de sa demande."""
    profile = getattr(user, "profile", None)
    if profile is not None and profile.cooperative_id:
        return profile.cooperative
    request = AccessRequest.objects.filter(user=user).select_related("cooperative").first()
    return request.cooperative if request else None


def create_request(*, cooperative, display_name: str, username: str, password: str):
    """Nouveau compte de membre, sans aucun accès, et sa demande « en attente »."""
    with transaction.atomic():
        user = get_user_model().objects.create_user(username=username, password=password)
        UserProfile.objects.create(user=user, role=perms.MEMBRE, cooperative=None, display_name=display_name)
        AccessRequest.objects.create(user=user, cooperative=cooperative, created_at=dates.now())
        audit.record(AuditEntry.ACCESS_REQUESTED, actor=user, target=user, cooperative=cooperative)
    logger.info("Demande d'accès : %s pour la coopérative %s", username, cooperative.code)
    return user


def create_account(*, by, role: str, display_name: str, username: str, email: str = "", cooperative=None,
                   partner=None, organization: str = "", kobo_username: str = ""):
    """Compte créé par un administrateur, sans mot de passe : la personne le choisit avec un code de premier accès.

    Un membre ajouté ainsi a l'accès tout de suite ; la décision garde son auteur, comme une demande acceptée."""
    with transaction.atomic():
        user = get_user_model().objects.create_user(
            username=username, email=BaseUserManager.normalize_email(email), password=None,
        )
        UserProfile.objects.create(user=user, role=role, cooperative=cooperative, partner=partner,
                                   organization=organization, kobo_username=kobo_username, display_name=display_name)
        if role == perms.MEMBRE:
            now = dates.now()
            AccessRequest.objects.create(user=user, cooperative=cooperative, created_at=now,
                                         status=AccessRequest.APPROVED, decided_at=now, decided_by=by)
        audit.record(AuditEntry.ACCOUNT_CREATED, actor=by, target=user, cooperative=cooperative,
                     detail=_profile_detail(role, partner, organization))
    logger.info("Compte créé : %s (%s) par %s", username, role, by.get_username())
    return user


def _profile_detail(role: str, partner, organization: str) -> str:
    """Profil du compte créé, pour le journal : « Agent de terrain du partenaire, Partenaire B »."""
    with translation.override("fr"):  # le journal est écrit une fois, en français
        parts = [str(dict(ROLES).get(role, role))]
    if partner is not None:
        parts.append(partner.name)
    if organization:
        parts.append(organization)
    return ", ".join(parts)


def set_active(target, active: bool, by) -> str:
    """Désactive (plus aucune connexion, session ouverte comprise) ou réactive un compte ; rien n'est effacé."""
    with transaction.atomic():
        target.is_active = active
        target.save(update_fields=["is_active"])
        if not active:
            OneTimeCode.objects.filter(user=target).delete()
        audit.record(AuditEntry.ACCOUNT_ENABLED if active else AuditEntry.ACCOUNT_DISABLED, actor=by, target=target)
    logger.info("Compte %s : %s par %s", "réactivé" if active else "désactivé", target.get_username(),
                by.get_username())
    profile = getattr(target, "profile", None)
    name = (profile.display_name if profile is not None else "") or target.get_username()
    if active:
        return gettext("Compte « %(name)s » réactivé : il peut de nouveau se connecter.") % {"name": name}
    return gettext("Compte « %(name)s » désactivé : il ne peut plus se connecter. Vous pourrez le réactiver.") % {
        "name": name}


def matching(users, query: str = ""):
    """Comptes dont l'identifiant, le nom, la coopérative ou le partenaire contient le texte cherché (sans tenir
    compte des accents ni des majuscules)."""
    query = fold(" ".join(query.split()))
    if not query:
        return users
    return users.filter(
        Q(username__plain__contains=query) | Q(profile__display_name__plain__contains=query)
        | Q(profile__cooperative__name__plain__contains=query) | Q(profile__partner__name__plain__contains=query)
        | Q(access_request__cooperative__name__plain__contains=query)
    )


def staff_groups(query: str = "") -> list[tuple[str, list]]:
    """Comptes actifs hors coopératives, par profil : PAM, sous-bureau, agences, agents des partenaires."""
    users = matching(get_user_model().objects.filter(is_active=True).select_related(*ROW_RELATIONS), query)
    return [(label, list(users.filter(profile__role=code).order_by(*french_order("profile__display_name"), "username")))
            for code, label in STAFF_GROUPS]


def disabled_accounts(query: str = "") -> list:
    """Comptes désactivés, de tout profil : le super administrateur peut les réactiver."""
    users = get_user_model().objects.filter(is_active=False).select_related(*ROW_RELATIONS)
    return list(matching(users, query).order_by("username"))


def _decide(request: AccessRequest, status: str, by) -> None:
    request.status = status
    request.decided_at = dates.now()
    request.decided_by = by
    request.save(update_fields=["status", "decided_at", "decided_by", "all_cooperatives"])


def _request_for(user, cooperative) -> AccessRequest:
    request, _created = AccessRequest.objects.get_or_create(
        user=user, defaults={"cooperative": cooperative, "created_at": dates.now()}
    )
    return request


def apply(action: str, target, by) -> str:
    """Applique une décision ; les droits (périmètre, profil) sont vérifiés par la vue avant l'appel."""
    profile = target.profile
    cooperative = target_cooperative(target)
    if profile.role != perms.MEMBRE or cooperative is None:
        raise AccessError(gettext("Ce compte n'est pas un membre de coopérative."))
    with transaction.atomic():
        request = _request_for(target, cooperative)
        if action == ACCEPT:
            if request.status == AccessRequest.APPROVED and profile.cooperative_id:
                raise AccessError(gettext("Ce membre a déjà accès à la coopérative."))
            profile.cooperative = request.cooperative
            profile.save(update_fields=["cooperative"])
            _decide(request, AccessRequest.APPROVED, by)
        elif action == REFUSE:
            if request.status != AccessRequest.PENDING:
                raise AccessError(gettext("Cette demande a déjà reçu une réponse."))
            _decide(request, AccessRequest.REFUSED, by)
        elif action == REVOKE:
            if not profile.cooperative_id:
                raise AccessError(gettext("Ce compte n'a pas d'accès à retirer."))
            profile.cooperative = None
            profile.save(update_fields=["cooperative"])
            _decide(request, AccessRequest.REVOKED, by)
        elif action == ALL:
            profile.role, profile.cooperative = perms.LECTEUR, None
            profile.save(update_fields=["role", "cooperative"])
            request.all_cooperatives = True
            _decide(request, AccessRequest.APPROVED, by)
        elif action == ADMINISTRATOR:
            if not profile.cooperative_id:
                raise AccessError(gettext("Donnez d'abord l'accès à ce membre."))
            # L'administrateur actuel devient membre (il garde l'accès) avant la nomination : un seul administrateur.
            UserProfile.objects.filter(role=perms.COOPERATIVE, cooperative=profile.cooperative).update(role=perms.MEMBRE)
            profile.role = perms.COOPERATIVE
            profile.save(update_fields=["role"])
        else:
            raise AccessError(gettext("Action inconnue."))
        audit.record(JOURNAL_ACTIONS[action], actor=by, target=target, cooperative=cooperative)
    logger.info("Accès : %s %s par %s", action, target.get_username(), by.get_username())
    return DONE_MESSAGES[action].format(name=profile.display_name or target.get_username(), cooperative=cooperative.name)


def coop_accounts(cooperatives, query: str = ""):
    """Comptes (administrateur, membres, demandes) des coopératives données, pour la page « Membres et accès »."""
    users = matching(get_user_model().objects.filter(is_active=True).select_related(*ROW_RELATIONS), query)
    attached = users.filter(profile__role__in=perms.COOP_ROLES, profile__cooperative__in=cooperatives)
    asking = users.filter(profile__role=perms.MEMBRE, profile__cooperative__isnull=True,
                          access_request__cooperative__in=cooperatives)
    return list(attached.order_by(*french_order("profile__cooperative__name"), "profile__role",
                                  *french_order("profile__display_name"))), list(
        asking.order_by("-access_request__created_at")
    )


def pending_count(user) -> int:
    """Demandes qui attendent une réponse de ce compte (badge du menu)."""
    cooperatives = perms.access_cooperatives(user)
    return AccessRequest.objects.filter(status=AccessRequest.PENDING, cooperative__in=cooperatives).count()
