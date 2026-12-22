"""Validation des contenus par la coordination.

Un contenu proposé par l'administrateur d'une agence attend la validation de la coordination avant d'être publié ; le PAM peut le
renvoyer avec une remarque. Ce que le PAM ajoute ou corrige lui-même est publié tout de suite. Un module s'en sert en
faisant hériter son modèle de `Reviewed`.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models, transaction
from django.utils.translation import gettext_lazy

from core import dates
from core import permissions as perms

PENDING = "attente"
PUBLISHED = "publie"
RETURNED = "renvoye"
STATES = ((PENDING, gettext_lazy("En attente de validation")), (PUBLISHED, gettext_lazy("Publié")),
          (RETURNED, gettext_lazy("Renvoyé à l'agence")))
NOTE_MAX = 300
NOTE_MIN = 3


class ReviewError(Exception):
    """Décision impossible ; le message dit pourquoi."""


class Reviewed(models.Model):
    review_status = models.CharField(gettext_lazy("état"), max_length=10, choices=STATES, default=PUBLISHED, db_index=True)
    organization = models.CharField(gettext_lazy("agence qui le propose"), max_length=10, blank=True)
    proposed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("proposé par"), null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")
    proposed_at = models.DateTimeField(gettext_lazy("proposé le"), null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("décidé par"), null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(gettext_lazy("décidé le"), null=True, blank=True)
    review_note = models.CharField(gettext_lazy("remarque de la coordination"), max_length=NOTE_MAX, blank=True)

    class Meta:
        abstract = True

    @property
    def is_published(self) -> bool:
        return self.review_status == PUBLISHED

    @property
    def source_label(self) -> str:
        """« de la FAO », « de l'ONUDI » ; vide pour un contenu du PAM."""
        from core.accounts import ORGANIZATION_OF

        return ORGANIZATION_OF.get(self.organization, "") if self.organization not in ("", "PAM") else ""


def published(queryset):
    return queryset.filter(review_status=PUBLISHED)


def visible_to(queryset, user):
    """Tout pour le PAM ; pour l'administrateur d'une agence, ce qui est publié et les propositions de son agence ;
    pour les autres comptes, ce qui est publié."""
    if perms.can_review_content(user):
        return queryset
    organization = perms.user_organization(user)
    if perms.role(user) == perms.AGENCY_ADMIN and organization:
        return queryset.filter(models.Q(review_status=PUBLISHED) | models.Q(organization=organization))
    return published(queryset)


def can_edit(user, item) -> bool:
    """Le PAM modifie tout. Une agence modifie ses propositions tant qu'elles ne sont pas publiées."""
    if perms.can_review_content(user):
        return True
    organization = perms.user_organization(user)
    return (perms.can_propose_content(user) and bool(organization) and item.organization == organization
            and item.review_status != PUBLISHED)


def submit(item, by) -> bool:
    """Prépare l'enregistrement d'un contenu ajouté ou corrigé (le module l'enregistre ensuite).
    Renvoie True s'il est publié tout de suite (il vient du PAM), False s'il attend la validation de la coordination."""
    if not perms.can_propose_content(by):
        raise ReviewError("Seuls la coordination et les administrateurs des agences proposent des contenus.")
    now = dates.now()
    if item.pk is None:
        item.organization = "" if perms.is_pam(by) else perms.user_organization(by)
        item.proposed_by = by
    item.proposed_at = item.proposed_at if perms.is_pam(by) and item.pk else now
    item.review_note = ""
    if perms.can_review_content(by):
        item.review_status, item.reviewed_by, item.reviewed_at = PUBLISHED, by, now
        return True
    item.review_status, item.reviewed_by, item.reviewed_at = PENDING, None, None
    return False


def _decide(item, by, status: str, note: str = "") -> None:
    if not perms.can_review_content(by):
        raise ReviewError("Seule la coordination valide les contenus proposés par les agences.")
    with transaction.atomic():
        locked = type(item).objects.select_for_update().get(pk=item.pk)
        if locked.review_status != PENDING:
            raise ReviewError("Ce contenu a déjà reçu une réponse.")
        locked.review_status, locked.reviewed_by, locked.reviewed_at = status, by, dates.now()
        locked.review_note = note
        locked.save(update_fields=["review_status", "reviewed_by", "reviewed_at", "review_note"])
    item.refresh_from_db()


def publish(item, by) -> None:
    _decide(item, by, PUBLISHED)


def send_back(item, by, note: str) -> None:
    note = (note or "").strip()
    if len(note) < NOTE_MIN:
        raise ReviewError("Écrivez ce que l'agence doit corriger.")
    _decide(item, by, RETURNED, note[:NOTE_MAX])
