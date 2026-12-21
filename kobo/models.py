"""Kobo simulé (soumissions au format de l'API v2), synchronisations et journal des échanges avec Kobo."""
from __future__ import annotations

from django.conf import settings
from django.db import models

from core import dates


class MockSubmission(models.Model):
    """Une soumission stockée dans le Kobo simulé ; `payload` suit exactement le format de l'API v2."""

    kobo_id = models.BigIntegerField("_id", unique=True)
    asset_uid = models.CharField("formulaire (uid Kobo)", max_length=64, db_index=True, default="aDemoSuiviEngagement27")
    payload = models.JSONField("soumission (format Kobo v2)")
    created_at = models.DateTimeField("créée le", auto_now_add=True)
    updated_at = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ["kobo_id"]
        verbose_name = "soumission Kobo (simulé)"
        verbose_name_plural = "soumissions Kobo (simulé)"

    def __str__(self) -> str:
        return f"Soumission {self.kobo_id}"


class SyncRun(models.Model):
    """Lecture d'un formulaire Kobo ; un clic sur « Synchroniser maintenant » lit tous les formulaires (même lot)."""

    started_at = models.DateTimeField("date")
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="lancée par", on_delete=models.SET_NULL, null=True, blank=True
    )
    mode = models.CharField("mode", max_length=10, default="mock")
    form = models.CharField("formulaire", max_length=20, default="suivi", db_index=True)
    batch = models.CharField("lot", max_length=32, blank=True, db_index=True)
    received = models.PositiveIntegerField("reçues", default=0)
    created = models.PositiveIntegerField("nouvelles", default=0)
    updated = models.PositiveIntegerField("modifiées", default=0)
    unchanged = models.PositiveIntegerField("inchangées", default=0)
    errors = models.JSONField("erreurs", default=list, blank=True)
    failed = models.BooleanField("échec de la connexion", default=False)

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

    uuid = models.CharField("numéro unique de la soumission", max_length=64, unique=True)
    form = models.CharField("formulaire", max_length=20, db_index=True)
    author = models.CharField("compte de la personne", max_length=150)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    sent_at = models.DateTimeField("envoyée le")

    class Meta:
        ordering = ["-sent_at", "-id"]
        verbose_name = "saisie envoyée à Kobo"
        verbose_name_plural = "saisies envoyées à Kobo"

    def __str__(self) -> str:
        return f"Saisie {self.uuid} ({self.form})"


class DeployedForm(models.Model):
    """Ce que la plateforme a déposé dans Kobo pour un formulaire. Elle compare cette empreinte à celle du formulaire
    d'aujourd'hui : si une liste a changé (coopérative, engagement, article, marché, message), il est à mettre à jour."""

    form = models.CharField("formulaire", max_length=20, unique=True)
    uid = models.CharField("identifiant dans Kobo", max_length=64)
    fingerprint = models.CharField("empreinte du contenu", max_length=64)
    sent_at = models.DateTimeField("déposé le")

    class Meta:
        verbose_name = "formulaire déposé dans Kobo"
        verbose_name_plural = "formulaires déposés dans Kobo"

    def __str__(self) -> str:
        return f"{self.form} ({self.uid})"


class KoboExchange(models.Model):
    """Journal : chaque lecture, écriture ou réception entre la plateforme et Kobo laisse une trace."""

    READ, WRITE, RECEIVE = "lecture", "ecriture", "reception"
    DIRECTIONS = {READ: "Lecture dans Kobo", WRITE: "Écriture dans Kobo", RECEIVE: "Reçu de Kobo"}

    at = models.DateTimeField("date")
    direction = models.CharField("sens", max_length=12, choices=list(DIRECTIONS.items()))
    form = models.CharField("formulaire", max_length=20)
    operation = models.CharField("opération", max_length=160)
    count = models.PositiveIntegerField("soumissions", default=0)
    ok = models.BooleanField("réussi", default=True)
    detail = models.TextField("détail", blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.SET_NULL, null=True, blank=True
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
