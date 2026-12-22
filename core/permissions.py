"""Le seul endroit qui décide des droits : périmètres et fonctions can_*.

- Un objet hors périmètre renvoie 404 (les vues utilisent `get_visible_cooperative`).
- Une page interdite au profil renvoie 403 (décorateur `allowed`).
- Coopérative : un seul administrateur (profil `cooperative`), seul à mettre à jour son plan et sa fiche et à donner
  l'accès ; des membres (profil `membre`) en lecture seule. Un membre ne voit rien tant que l'accès ne lui est pas donné.
- Le PAM (super administrateur et sous-bureau) confirme ce que les coopératives envoient et valide les contenus que
  proposent les administrateurs des agences. Les agents de terrain et les lecteurs consultent seulement.
- Les agences des Nations unies et les institutions comme le MINADER ont un compte de lecture (profil `lecteur`) :
  les mêmes écrans, sans aucune modification.
"""
from __future__ import annotations

from functools import wraps

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.utils.translation import gettext

from core import modules

ADMIN = "admin"
SUIVI = "suivi"
LECTEUR = "lecteur"
AGENCY_ADMIN = "agence"  # administrateur d'une agence : propose des contenus, publiés après validation de la coordination
AGENT = "agent"  # agent de terrain du partenaire : consulte seulement
COOPERATIVE = "cooperative"  # administrateur de la coopérative (un seul par coopérative)
MEMBRE = "membre"  # membre de la coopérative : lecture seule
ALL_ROLES = (ADMIN, SUIVI, LECTEUR, AGENCY_ADMIN, AGENT, COOPERATIVE, MEMBRE)
COOP_ROLES = (COOPERATIVE, MEMBRE)
PAM_ROLES = (ADMIN, SUIVI)
TEAM_ROLES = (ADMIN, SUIVI, LECTEUR, AGENCY_ADMIN, AGENT)


def role(user) -> str:
    if user is None or not getattr(user, "is_authenticated", False):
        return ""
    profile = getattr(user, "profile", None)
    if profile is not None:
        return profile.role
    return ADMIN if user.is_superuser else ""


def _profile(user):
    return getattr(user, "profile", None)


def is_pam(user) -> bool:
    """Le PAM, chef de file : super administrateur et sous-bureau."""
    return role(user) in PAM_ROLES


def user_organization(user) -> str:
    return getattr(_profile(user), "organization", "") or ""


def user_cooperative_id(user) -> int | None:
    """Coopérative d'un administrateur ou d'un membre ; None tant que l'accès n'est pas donné."""
    profile = _profile(user)
    if role(user) in COOP_ROLES and profile is not None:
        return profile.cooperative_id
    return None


def user_partner_id(user) -> int | None:
    profile = _profile(user)
    if role(user) == AGENT and profile is not None:
        return profile.partner_id
    return None


def is_cooperative(user) -> bool:
    """Compte d'une coopérative (administrateur ou membre) : espace mobile, sa coopérative seulement."""
    return role(user) in COOP_ROLES


def is_coop_admin(user) -> bool:
    return role(user) == COOPERATIVE and user_cooperative_id(user) is not None


def has_data_access(user) -> bool:
    """Faux pour un compte sans profil connu et pour un membre dont l'accès n'est pas (ou plus) donné."""
    current = role(user)
    if current not in ALL_ROLES:
        return False
    return current not in COOP_ROLES or user_cooperative_id(user) is not None


# --- Périmètres ----------------------------------------------------------------------


def scope_cooperatives(user):
    """Coopératives que le compte peut voir en détail (plans, visites, stocks, séances)."""
    from plans.models import Cooperative

    current = role(user)
    if current in TEAM_ROLES:
        return Cooperative.objects.all()
    if current in COOP_ROLES and user_cooperative_id(user) is not None:
        return Cooperative.objects.filter(pk=user_cooperative_id(user))
    return Cooperative.objects.none()


def managed_cooperatives(user):
    """Coopératives pour lesquelles le compte saisit (formulaire Kobo, séances SBCC) : le PAM seulement."""
    from plans.models import Cooperative

    return Cooperative.objects.all() if is_pam(user) else Cooperative.objects.none()


def followed_cooperatives(user):
    """Coopératives suivies par un agent de terrain, celles de son partenaire : il voit leurs alertes, fiches et
    documents."""
    from plans.models import Cooperative

    partner_id = user_partner_id(user)
    return Cooperative.objects.filter(partner_id=partner_id) if partner_id else Cooperative.objects.none()


def stock_cooperatives(user):
    """Coopératives dont le compte peut ajouter des mouvements de stock (jamais un membre : lecture seule)."""
    if role(user) == COOPERATIVE:
        return scope_cooperatives(user)
    return managed_cooperatives(user)


def access_cooperatives(user):
    """Coopératives dont le compte donne ou retire l'accès : toutes (super administrateur), la sienne (administrateur)."""
    from plans.models import Cooperative

    if role(user) == ADMIN:
        return Cooperative.objects.all()
    if is_coop_admin(user):
        return scope_cooperatives(user)
    return Cooperative.objects.none()


def alert_cooperatives(user):
    """Coopératives dont le compte reçoit les alertes."""
    from plans.models import Cooperative

    current = role(user)
    if current in (ADMIN, SUIVI, LECTEUR, AGENCY_ADMIN):
        return Cooperative.objects.all()
    if current == AGENT:
        return followed_cooperatives(user)
    if current in COOP_ROLES:
        return scope_cooperatives(user)
    return Cooperative.objects.none()


def dashboard_cooperatives(user):
    """Coopératives comptées dans le tableau de bord et les résumés de l'accueil : toutes pour les équipes, la sienne
    seulement pour un compte de coopérative (administrateur ou membre)."""
    from plans.models import Cooperative

    if not has_data_access(user):
        return Cooperative.objects.none()
    if role(user) in COOP_ROLES:
        return scope_cooperatives(user)
    return Cooperative.objects.all()


def can_view_cooperative(user, cooperative) -> bool:
    return cooperative is not None and scope_cooperatives(user).filter(pk=cooperative.pk).exists()


def get_visible_cooperative(user, code: str):
    """La coopérative si le compte peut la voir, sinon 404 (même si elle existe)."""
    cooperative = scope_cooperatives(user).filter(code=str(code).upper()).first()
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    return cooperative


# --- Fonctions de la matrice ------------------------------------------------------------


def can_view_dashboard(user) -> bool:
    return has_data_access(user)


def can_view_late_list(user) -> bool:
    return role(user) in TEAM_ROLES


def can_edit_sheet(user, cooperative=None) -> bool:
    """Seul l'administrateur de la coopérative (la personne désignée) met sa fiche à jour."""
    if not is_coop_admin(user):
        return False
    return cooperative is None or user_cooperative_id(user) == cooperative.pk


def can_confirm_update(user, cooperative=None) -> bool:
    """Le PAM confirme (ou renvoie) ce que la coopérative envoie."""
    return is_pam(user)


def can_correct_profile(user) -> bool:
    """Corriger une erreur dans la fiche, le profil de maturité ou le diagnostic d'une coopérative : la coordination."""
    return is_pam(user)


def can_view_profile(user, cooperative) -> bool:
    """Le profil d'une coopérative (fiche, maturité, diagnostic) : ses propres comptes ; la coordination, les agences,
    le MINADER et les autres institutions, en lecture ; l'agent de son partenaire."""
    current = role(user)
    if current in COOP_ROLES:
        return user_cooperative_id(user) == cooperative.pk
    if current in (ADMIN, SUIVI, LECTEUR, AGENCY_ADMIN):
        return True
    if current == AGENT:
        return getattr(_profile(user), "partner_id", None) == cooperative.partner_id
    return False


def can_view_documents(user, cooperative) -> bool:
    """Les membres et l'administrateur de la coopérative, le PAM, l'agent de son partenaire.
    Pas les agences, ni les autres coopératives."""
    if cooperative is None:
        return False
    current = role(user)
    if current in (ADMIN, SUIVI):
        return True
    if current == AGENT:
        partner_id = getattr(_profile(user), "partner_id", None)
        return partner_id is not None and cooperative.partner_id == partner_id
    if current in COOP_ROLES:
        return user_cooperative_id(user) == cooperative.pk
    return False


def can_manage_documents(user, cooperative) -> bool:
    """L'administrateur de la coopérative (pour la sienne) et le super administrateur déposent et retirent."""
    if cooperative is None:
        return False
    if role(user) == ADMIN:
        return True
    return is_coop_admin(user) and user_cooperative_id(user) == cooperative.pk


def can_view_sheets(user) -> bool:
    """Page « Fiche et documents » d'une coopérative : le PAM et les agents (ceux de son partenaire)."""
    return role(user) in (ADMIN, SUIVI, AGENT)


def can_declare_progress(user, cooperative=None) -> bool:
    """Comme pour la fiche, seul l'administrateur de la coopérative déclare l'avancement de son plan."""
    return can_edit_sheet(user, cooperative)


def can_verify_declaration(user, cooperative=None) -> bool:
    """Le PAM vérifie la déclaration avant qu'elle parte dans Kobo et compte dans le plan."""
    return can_confirm_update(user, cooperative)


def can_view_declarations(user) -> bool:
    """Page « Déclarations des coopératives » : le PAM (qui les vérifie) et les agents (qui suivent leurs
    coopératives)."""
    return role(user) in (ADMIN, SUIVI, AGENT)


def can_view_updates(user) -> bool:
    """Journal des mises à jour des fiches : le PAM (qui les confirme) et les agents (qui suivent leurs coopératives)."""
    return role(user) in (ADMIN, SUIVI, AGENT)


def can_load_references(user) -> bool:
    """Charger les listes de référence depuis la page « Modules » : le super administrateur seulement."""
    return role(user) == ADMIN


def can_view_modules(user) -> bool:
    """Page « Modules » : équipes du PAM, agences et partenaires (pas les comptes de coopérative)."""
    return role(user) in TEAM_ROLES


def can_view_plans_list(user) -> bool:
    return role(user) in TEAM_ROLES


def can_import(user) -> bool:
    return role(user) in (ADMIN, SUIVI)


def can_sync(user) -> bool:
    return role(user) in (ADMIN, SUIVI)


def can_simulate(user, cooperative=None) -> bool:
    return is_pam(user)


def can_edit_stock(user, cooperative=None) -> bool:
    """Le PAM, et l'administrateur de la coopérative pour son propre magasin."""
    if is_pam(user):
        return True
    return is_coop_admin(user) and (cooperative is None or cooperative.pk == user_cooperative_id(user))


def can_edit_prices(user) -> bool:
    return is_pam(user)


def can_add_sbcc(user, cooperative=None) -> bool:
    return is_pam(user)


def can_view_emails(user) -> bool:
    return role(user) in (ADMIN, SUIVI, LECTEUR, AGENCY_ADMIN)


def can_manage_access(user, cooperative=None) -> bool:
    """Donner ou retirer l'accès aux membres : l'administrateur de la coopérative (la sienne) ou le super administrateur.
    Le sous-bureau, les lecteurs, les agents et les membres ne donnent aucun accès."""
    if role(user) == ADMIN:
        return True
    if not is_coop_admin(user):
        return False
    return cooperative is None or cooperative.pk == user_cooperative_id(user)


def can_give_code(user, account) -> bool:
    """« Donner un code » (premier accès, mot de passe oublié). Le super administrateur : à tout compte actif sauf le
    sien. L'administrateur d'une coopérative : aux membres qui ont accès à la sienne."""
    if account is None or account.pk == getattr(user, "pk", None) or not account.is_active:
        return False
    if role(user) == ADMIN:
        return True
    own = user_cooperative_id(user) if is_coop_admin(user) else None
    return own is not None and role(account) == MEMBRE and user_cooperative_id(account) == own


def can_grant_all_cooperatives(user) -> bool:
    """Seul le super administrateur donne l'accès à toutes les coopératives ou nomme un administrateur de coopérative."""
    return role(user) == ADMIN


def can_send_digest(user) -> bool:
    """« Envoyer maintenant » sur la page des courriels de démonstration ; fermé sur le lien public."""
    return bool(settings.DEMO_MODE) and not settings.PUBLIC_MODE and role(user) in (ADMIN, SUIVI)


def can_share(user) -> bool:
    return role(user) in (ADMIN, SUIVI)


def can_edit_sbcc_messages(user) -> bool:
    """Images des messages de sensibilisation : l'équipe du PAM (super administrateur et sous-bureau)."""
    return is_pam(user)


def can_propose_content(user) -> bool:
    """Proposer un message de sensibilisation ou un conseil agricole : le PAM, et l'administrateur d'une agence."""
    if is_pam(user):
        return True
    return role(user) == AGENCY_ADMIN and bool(user_organization(user))


def can_review_content(user) -> bool:
    """Valider un contenu proposé par une agence avant sa publication : le PAM seulement."""
    return is_pam(user)


def can_reset_demo(user) -> bool:
    return bool(settings.DEMO_MODE) and role(user) in (ADMIN, SUIVI)


def can_download_backup(user) -> bool:
    """La sauvegarde contient tous les comptes et toutes les données : le super administrateur seulement."""
    return role(user) == ADMIN


def can_open_admin(user) -> bool:
    return role(user) == ADMIN and bool(getattr(user, "is_staff", False))


def module_enabled(name: str) -> bool:
    return modules.setting_enabled(name)


# --- Décorateur pour les vues -----------------------------------------------------------


def allowed(check):
    """Vue réservée : 403 (page en français) si `check(user)` est faux."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not check(request.user):
                raise PermissionDenied(gettext("Cette page n'est pas ouverte à votre profil."))
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def requires_module(name: str):
    """Vue d'un module désactivé par le réglage MODULES : 404."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not module_enabled(name):
                raise Http404(gettext("Module désactivé."))
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def can_validate(user) -> bool:
    """Valider, mettre en attente ou refuser une visite reçue de Kobo ; le statut repart dans Kobo."""
    return is_pam(user)
