"""Kobo simulé (soumissions au format de l'API v2), synchronisations et journal des échanges avec Kobo."""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy

from core import dates


class MockSubmission(models.Model):
    """Une soumission stockée dans le Kobo simulé ; `payload` suit exactement le format de l'API v2."""

    kobo_id = models.BigIntegerField("_id", unique=True)
    asset_uid = models.CharField(gettext_lazy("formulaire (uid Kobo)"), max_length=64, db_index=True, default="aDemoSuiviEngagement27")
    payload = models.JSONField(gettext_lazy("soumission (format Kobo v2)"))
    created_at = models.DateTimeField(gettext_lazy("créée le"), auto_now_add=True)
    updated_at = models.DateTimeField(gettext_lazy("modifiée le"), auto_now=True)

    class Meta:
        ordering = ["kobo_id"]
        verbose_name = "soumission Kobo (simulé)"
        verbose_name_plural = "soumissions Kobo (simulé)"

    def __str__(self) -> str:
        return f"Soumission {self.kobo_id}"


class SyncRun(models.Model):
    """Lecture d'un formulaire Kobo ; un clic sur « Synchroniser maintenant » lit tous les formulaires (même lot)."""

    started_at = models.DateTimeField(gettext_lazy("date"))
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("lancée par"), on_delete=models.SET_NULL, null=True, blank=True
    )
    mode = models.CharField(gettext_lazy("mode"), max_length=10, default="mock")
    form = models.CharField(gettext_lazy("formulaire"), max_length=20, default="suivi", db_index=True)
    batch = models.CharField(gettext_lazy("lot"), max_length=32, blank=True, db_index=True)
    received = models.PositiveIntegerField(gettext_lazy("reçues"), default=0)
    created = models.PositiveIntegerField(gettext_lazy("nouvelles"), default=0)
    updated = models.PositiveIntegerField(gettext_lazy("modifiées"), default=0)
    unchanged = models.PositiveIntegerField(gettext_lazy("inchangées"), default=0)
    errors = models.JSONField(gettext_lazy("erreurs"), default=list, blank=True)
    failed = models.BooleanField(gettext_lazy("échec de la connexion"), default=False)

    class Meta:
        ordering = ["-started_at", "-id"]
        verbose_name = "synchronisation Kobo"
        verbose_name_plural = "synchronisations Kobo"

    def __str__(self) -> str:
        return f"Synchronisation du {self.started_at:%d/%m/%Y %H:%M} ({self.form})"

    @property
    def error_count(self) -> int:
        return len(self.errors or [])


class SentEntry(models.Model):
    """Saisie faite dans la plateforme et envoyée au vrai Kobo : qui l'a faite.

    Kobo note comme auteur le compte du jeton de la plateforme. Quand la soumission revient (synchronisation ou
    réception en direct), la plateforme retrouve ici la personne, par le numéro unique de la soumission."""

    uuid = models.CharField(gettext_lazy("numéro unique de la soumission"), max_length=64, unique=True)
    form = models.CharField(gettext_lazy("formulaire"), max_length=20, db_index=True)
    author = models.CharField(gettext_lazy("compte de la personne"), max_length=150)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    sent_at = models.DateTimeField(gettext_lazy("envoyée le"))

    class Meta:
        ordering = ["-sent_at", "-id"]
        verbose_name = "saisie envoyée à Kobo"
        verbose_name_plural = "saisies envoyées à Kobo"

    def __str__(self) -> str:
        return f"Saisie {self.uuid} ({self.form})"


class DeployedForm(models.Model):
    """Ce que la plateforme a déposé dans Kobo pour un formulaire. Elle compare cette empreinte à celle du formulaire
    d'aujourd'hui : si une liste a changé (coopérative, engagement, article, marché, message), il est à mettre à jour."""

    form = models.CharField(gettext_lazy("formulaire"), max_length=20, unique=True)
    uid = models.CharField(gettext_lazy("identifiant dans Kobo"), max_length=64)
    fingerprint = models.CharField(gettext_lazy("empreinte du contenu"), max_length=64)
    sent_at = models.DateTimeField(gettext_lazy("déposé le"))

    class Meta:
        verbose_name = "formulaire déposé dans Kobo"
        verbose_name_plural = "formulaires déposés dans Kobo"

    def __str__(self) -> str:
        return f"{self.form} ({self.uid})"


class KoboExchange(models.Model):
    """Journal : chaque lecture, écriture ou réception entre la plateforme et Kobo laisse une trace."""

    READ, WRITE, RECEIVE = "lecture", "ecriture", "reception"
    DIRECTIONS = {READ: gettext_lazy("Lecture dans Kobo"), WRITE: gettext_lazy("Écriture dans Kobo"),
                  RECEIVE: gettext_lazy("Reçu de Kobo")}

    at = models.DateTimeField(gettext_lazy("date"))
    direction = models.CharField(gettext_lazy("sens"), max_length=12, choices=list(DIRECTIONS.items()))
    form = models.CharField(gettext_lazy("formulaire"), max_length=20)
    operation = models.CharField(gettext_lazy("opération"), max_length=160)
    count = models.PositiveIntegerField(gettext_lazy("soumissions"), default=0)
    ok = models.BooleanField(gettext_lazy("réussi"), default=True)
    detail = models.TextField(gettext_lazy("détail"), blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.SET_NULL, null=True, blank=True
    )

    class Meta:
        ordering = ["-at", "-id"]
        verbose_name = "échange avec Kobo"
        verbose_name_plural = "journal des échanges avec Kobo"

    def __str__(self) -> str:
        return f"{self.get_direction_display()} : {self.operation}"

    @classmethod
    def record(cls, direction: str, form: str, operation: str, count: int = 0, ok: bool = True,
               detail: str = "", user=None) -> "KoboExchange":
        return cls.objects.create(
            at=dates.now(), direction=direction, form=form, operation=operation[:160], count=count, ok=ok,
            detail=detail[:2000], user=user if getattr(user, "is_authenticated", False) else None,
        )
