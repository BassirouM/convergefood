"""Journal des accès : qui a fait quoi sur les comptes et les accès, et quand.

Une ligne par événement, jamais modifiée : accès demandé, donné, refusé ou retiré ; administrateur nommé ; compte
créé, désactivé ou réactivé ; code donné, envoyé par courriel ou utilisé ; mot de passe changé.
- Les identifiants sont recopiés : la ligne reste lisible si un compte est effacé.
- Un code n'y est jamais écrit.
- Le super administrateur lit tout ; l'administrateur d'une coopérative lit ce qui concerne la sienne.
"""
from __future__ import annotations

from django.db.models import Q
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from core import dates
from core import permissions as perms
from core.models import AuditEntry
from core.text import fold

LIMIT = 200
DETAIL_MAX = 200
SENTENCES = {
    AuditEntry.ACCESS_REQUESTED: _("{target} a demandé l'accès"),
    AuditEntry.ACCESS_GIVEN: _("{actor} a donné l'accès à {target}"),
    AuditEntry.ACCESS_REFUSED: _("{actor} a refusé la demande de {target}"),
    AuditEntry.ACCESS_REMOVED: _("{actor} a retiré l'accès à {target}"),
    AuditEntry.ACCESS_ALL: _("{actor} a donné à {target} l'accès à toutes les coopératives"),
    AuditEntry.ADMINISTRATOR_NAMED: _("{actor} a nommé {target} administrateur de la coopérative"),
    AuditEntry.ACCOUNT_CREATED: _("{actor} a créé le compte {target}"),
    AuditEntry.ACCOUNT_DISABLED: _("{actor} a désactivé le compte {target}"),
    AuditEntry.ACCOUNT_ENABLED: _("{actor} a réactivé le compte {target}"),
    AuditEntry.CODE_GIVEN: _("{actor} a donné un code à {target}"),
    AuditEntry.CODE_MAILED: _("Un code est parti par courriel pour {target}"),
    AuditEntry.CODE_USED: _("{target} a choisi son mot de passe avec un code"),
    AuditEntry.PASSWORD_CHANGED: _("{target} a changé son mot de passe"),
    AuditEntry.PRODUCTION_OPENED: _("Production ouverte depuis la console du serveur : {target} est le premier super administrateur"),
    AuditEntry.CONSOLE_CODE: _("Un code a été créé pour {target} depuis la console du serveur"),
    AuditEntry.BACKUP_DOWNLOADED: _("{actor} a téléchargé une sauvegarde"),
}


def _username(user) -> str:
    return user.get_username() if user is not None else ""


def _cooperative_of(user):
    profile = getattr(user, "profile", None)
    return profile.cooperative if profile is not None and profile.cooperative_id else None


def record(action: str, *, actor=None, target=None, cooperative=None, detail: str = "", at=None) -> AuditEntry:
    """Écrit une ligne. La coopérative est, à défaut, celle du compte concerné."""
    return AuditEntry.objects.create(
        at=at or dates.now(), action=action,
        actor=actor, actor_name=_username(actor), target=target, target_name=_username(target),
        cooperative=cooperative if cooperative is not None else _cooperative_of(target),
        detail=detail[:DETAIL_MAX],
    )


def sentence(entry: AuditEntry) -> str:
    """La ligne en une phrase : « coop.esp a donné l'accès à membre.esp »."""
    pattern = SENTENCES.get(entry.action, entry.get_action_display())
    return pattern.format(actor=entry.actor_name or gettext("Un compte effacé"),
                          target=entry.target_name or gettext("un compte effacé"))


def entries_for(user, query: str = "", limit: int = LIMIT) -> list[AuditEntry]:
    """Les dernières lignes que ce compte peut lire, les plus récentes d'abord."""
    rows = AuditEntry.objects.select_related("cooperative")
    if not perms.can_grant_all_cooperatives(user):
        rows = rows.filter(cooperative__in=perms.access_cooperatives(user))
    query = fold(" ".join(query.split()))  # sans tenir compte des accents ni des majuscules
    if query:
        rows = rows.filter(Q(actor_name__plain__contains=query) | Q(target_name__plain__contains=query)
                           | Q(cooperative__name__plain__contains=query))
    return list(rows.order_by("-at", "-pk")[:limit])
